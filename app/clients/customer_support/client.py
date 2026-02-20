import json
import uuid
from pathlib import Path
from typing import Dict, List, Optional

from langgraph.graph import END, StateGraph

from app.clients.customer_support import prompts
from app.clients.customer_support.pydantic_schema import (
    ChatMessage,
    ChatResponse,
    ConversationStateSummary,
    IntentEmailSchema,
    CancelReasonSchema,
)
from app.clients.customer_support.state import CancelReason, Intent, Message, SupportState
from app.clients.customer_support.tools import (
    create_retention_offer_tool,
    extract_email_from_messages,
    get_billing_retention_offer,
    get_customer_data,
    retrieve_benefits_context,
    retrieve_return_context,
    retrieve_tech_context,
    update_customer_status,
)
from app.core.llm import get_llm
from app.utils import create_prompt
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import PydanticOutputParser
from pydantic import BaseModel


def _history_text(messages: List[Message]) -> str:
    lines = []
    for m in messages[-10:]:
        lines.append(f"{m['role']}: {m['content']}")
    return "\n".join(lines)


BASE_DIR = Path(__file__).resolve().parents[3]
CONVERSATION_STATES_DIR = BASE_DIR / "conversation_states"
CONVERSATION_STATES_DIR.mkdir(exist_ok=True)


class CustomerSupportGraphClient:
    def __init__(self) -> None:
        self._graph = self._build_graph()
        self._sessions: Dict[str, SupportState] = {}
    
    def _get_state_file_path(self, conversation_id: str) -> Path:
        return CONVERSATION_STATES_DIR / f"{conversation_id}.json"
    
    def _load_persisted_state(self, conversation_id: str) -> Optional[Dict]:
        state_file = self._get_state_file_path(conversation_id)
        if state_file.exists():
            try:
                with open(state_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except (json.JSONDecodeError, IOError):
                return None
        return None
    
    def _save_persisted_state(self, conversation_id: str, state: SupportState) -> None:
        state_file = self._get_state_file_path(conversation_id)
        
        persisted_data = {
            "customer_email": state.get("customer_email"),
            "customer_profile": state.get("customer_profile"),
            "previous_intent": state.get("previous_intent"),
            "intent": state.get("intent"),
        }
        
        if persisted_data["customer_profile"] and isinstance(persisted_data["customer_profile"], dict):
            persisted_data["customer_profile"] = dict(persisted_data["customer_profile"])
        
        try:
            with open(state_file, "w", encoding="utf-8") as f:
                json.dump(persisted_data, f, indent=2, default=str)
        except IOError:
            pass
    
    def _merge_persisted_state(self, state: SupportState, conversation_id: str) -> SupportState:
        persisted = self._load_persisted_state(conversation_id)
        if not persisted:
            return state
        
        if persisted.get("customer_email"):
            state["customer_email"] = persisted["customer_email"]
        
        if persisted.get("customer_profile"):
            state["customer_profile"] = persisted["customer_profile"]
        
        if not state.get("previous_intent"):
            if persisted.get("intent"):
                state["previous_intent"] = persisted.get("intent")
            elif persisted.get("previous_intent"):
                state["previous_intent"] = persisted.get("previous_intent")
        
        if not state.get("intent") and persisted.get("intent"):
            state["intent"] = persisted.get("intent")
        
        return state

    def extract_email_node(self, state: SupportState) -> SupportState:
        new_state: SupportState = {"email_extraction_attempted": True}

        if state.get("email_validated"):
            return new_state

        messages = state.get("messages") or []
        extracted_email = extract_email_from_messages(messages)

        existing_email = state.get("customer_email")
        if existing_email and messages:
            last_message = messages[-1].get("content", "").lower().strip()
            affirmative_responses = ["yes", "correct", "that's right", "that is correct", "yep", "yeah", "right", "confirmed"]
            if last_message in affirmative_responses or any(resp in last_message for resp in ["yes", "correct", "right"]):
                new_state["email_confirmed"] = True

        if extracted_email:
            if not existing_email or existing_email != extracted_email:
                new_state["customer_email"] = extracted_email
                if not state.get("email_confirmed"):
                    new_state["email_confirmed"] = False
            elif messages and extracted_email in messages[-1].get("content", ""):
                new_state["email_confirmed"] = True

        return new_state

    def state_evaluator_node(self, state: SupportState) -> SupportState:
        current_intent = state.get("intent")
        if not current_intent:
            current_intent = state.get("previous_intent") or "billing"
            base_updates: SupportState = {"intent": current_intent}
        else:
            base_updates = {}

        customer_email = state.get("customer_email")
        profile = state.get("customer_profile")
        
        print(f"DEBUG state_evaluator: customer_email={customer_email}, profile={'exists' if profile else 'None'}, intent={current_intent}")
        print(f"DEBUG state_evaluator: state keys={list(state.keys())}")
        
        email_validated = bool(customer_email)
        profile_validated = bool(profile)
        
        if not email_validated:
            intent_classifier_msg = state.get("intent_classifier_msg")
            if not intent_classifier_msg:
                intent_classifier_msg = "request_email"
            return {
                **base_updates,
                "intent_classifier_msg": intent_classifier_msg,
                "route": "conversation",
            }

        if not profile_validated:
            print(f"DEBUG state_evaluator: Attempting to load profile for email={customer_email}")
            profile = get_customer_data(customer_email)
            if not profile:
                print(f"DEBUG state_evaluator: Profile not found for {customer_email}, but email is valid. Routing based on intent.")
            else:
                print(f"DEBUG state_evaluator: Profile loaded successfully for {customer_email}")
                base_updates = {**base_updates, "customer_profile": profile}
        elif profile:
            base_updates = {**base_updates, "customer_profile": profile}

        intent_classifier_msg = state.get("intent_classifier_msg")
        if intent_classifier_msg:
            return {**base_updates, "route": "conversation"}

        intent = current_intent
        if intent == "tech":
            next_route = "tech"
        elif intent == "billing":
            next_route = "billing"
        elif intent == "return":
            next_route = "return"
        elif intent == "cancel":
            cancel_reason = state.get("cancel_reason")
            final_action = state.get("final_action")
            if not cancel_reason:
                next_route = "cancel_reason"
            elif cancel_reason in {"financial_hardship", "product_issues", "service_value"} and not state.get(
                "retention_offer"
            ) and not final_action:
                next_route = "retention"
            elif final_action and not state.get("processed"):
                next_route = "process"
            else:
                next_route = "noop"
        else:
            next_route = "billing"

        return {**base_updates, "route": next_route}

    def intent_classifier_node(self, state: SupportState) -> SupportState:
        from app.clients.customer_support.prompts.intent_classifier import (
            SYSTEM_PROMPT,
            build_prompt,
        )
        messages = state.get("messages") or []
        history = _history_text(messages[:-1])
        message = messages[-1]["content"] if messages else ""
        previous_intent = state.get("previous_intent")
        human_prompt = build_prompt(history, message, previous_intent)

        parser = PydanticOutputParser(pydantic_object=IntentEmailSchema)
        format_instructions = parser.get_format_instructions()
        escaped_format_instructions = format_instructions.replace("{", "{{").replace("}", "}}")
        escaped_system_prompt = SYSTEM_PROMPT.replace("{", "{{").replace("}", "}}")
        full_system_prompt = f"{escaped_system_prompt}\n\n{escaped_format_instructions}"
        
        prompt = create_prompt(full_system_prompt, "{input}")
        chain = prompt | get_llm() | parser

        try:
            result: IntentEmailSchema = chain.invoke({"input": human_prompt})
            print("*"*100)
            print(f"Intent classifier result: {result}")
            print("*"*10)
            
            current_intent = state.get("intent")
            new_intent = result.intent or "other"
            
            new_state: SupportState = {
                "intent": new_intent,
                "intent_classifier_msg": result.intent_classifier_msg or None,
                "email_extraction_attempted": True,
            }
            
            if state.get("customer_email"):
                new_state["customer_email"] = state.get("customer_email")
                print(f"DEBUG intent_classifier: Preserving existing email={new_state['customer_email']}")
            
            if current_intent and current_intent != new_intent:
                new_state["previous_intent"] = current_intent
            elif state.get("previous_intent"):
                new_state["previous_intent"] = state.get("previous_intent")

            email = result.email
            email_provided = bool(result.email_provided)
            if isinstance(email, str) and email.strip():
                new_state["customer_email"] = email.strip().lower()
                if email_provided:
                    new_state["email_confirmed"] = True
                print(f"DEBUG intent_classifier: Extracted NEW email={new_state['customer_email']}, email_provided={email_provided}")
            else:
                print(f"DEBUG intent_classifier: No email extracted from LLM, email={email}, email_provided={email_provided}")
            
            print(f"DEBUG intent_classifier: Returning state with keys={list(new_state.keys())}, customer_email={new_state.get('customer_email')}")
            return new_state
        except Exception:
            return {"intent": "other"}

    def tech_agent_node(self, state: SupportState) -> SupportState:
        from app.clients.customer_support.prompts.tech_specialist import (
            SYSTEM_PROMPT,
            build_prompt,
        )

        messages = state.get("messages") or []
        history = _history_text(messages[:-1])
        message = messages[-1]["content"] if messages else ""

        tech_context = retrieve_tech_context(message)

        return_context = retrieve_return_context(message)

        offer_summary = ""
        cancel_reason = state.get("cancel_reason")
        if cancel_reason:
            from app.clients.customer_support.tools import calculate_retention_offer

            offer = calculate_retention_offer(state)
            if offer:
                offer_summary = offer.get("description", "")

        customer_profile = state.get("customer_profile")
        customer_context = ""
        if customer_profile:
            customer_context = (
                f"Customer: {customer_profile.get('name', 'N/A')}, "
                f"Device: {customer_profile.get('device', 'N/A')}, "
                f"Plan: {customer_profile.get('plan_type', 'N/A')}, "
                f"Tier: {customer_profile.get('tier', 'N/A')}"
            )

        prompt = build_prompt(
            history=history,
            message=message,
            tech_context=tech_context,
            return_context=return_context,
            retention_offer_summary=offer_summary,
            customer_context=customer_context,
        )

        prompt_tmpl = ChatPromptTemplate.from_messages(
            [
                ("system", SYSTEM_PROMPT),
                ("user", "{input}"),
            ]
        )
        chain = prompt_tmpl | get_llm()
        result = chain.invoke({"input": prompt})
        content = getattr(result, "content", str(result))
        messages.append({"role": "assistant", "content": content})
        return {"messages": messages}

    def billing_agent_node(self, state: SupportState) -> SupportState:
        from app.clients.customer_support.prompts.billing_handler import (
            SYSTEM_PROMPT,
            build_prompt,
        )
        messages = state.get("messages") or []
        history = _history_text(messages[:-1])
        message = messages[-1]["content"] if messages else ""
        
        customer_profile = state.get("customer_profile")
        customer_context = ""
        if customer_profile:
            customer_context = (
                f"Customer: {customer_profile.get('name', 'N/A')}, "
                f"Plan: {customer_profile.get('plan_type', 'N/A')}, "
                f"Monthly Charge: ${customer_profile.get('monthly_charge', 0):.2f}, "
                f"Tier: {customer_profile.get('tier', 'N/A')}"
            )
        
        offer_summary = ""
        benefits_context = ""
        message_lower = message.lower()
        care_plus_keywords = ["care+", "care plus", "never used", "get rid", "worth it", "value"]
        
        if any(keyword in message_lower for keyword in care_plus_keywords):
            offer = get_billing_retention_offer(state)
            if offer:
                offer_desc = offer.get("description", "")
                offer_type = offer.get("type", "")
                offer_details = offer.get("details", {})
                
                if offer_type == "downgrade":
                    new_cost = offer_details.get("new_cost", "")
                    savings = offer_details.get("savings", "")
                    new_plan = offer_details.get("new_plan", "")
                    if new_cost:
                        offer_summary = f"{offer_desc}"
                        if savings:
                            offer_summary += f" (Save ${savings}/month)"
                        if new_plan:
                            offer_summary += f" - New cost: ${new_cost}/month"
                elif offer_type == "trial_extension":
                    duration = offer_details.get("duration_months", "")
                    refund = offer_details.get("refund_promise", "")
                    offer_summary = f"{offer_desc}"
                    if duration:
                        offer_summary += f" ({duration} months)"
                    if refund:
                        offer_summary += f" - {refund}"
                else:
                    offer_summary = offer_desc
            
            benefits_context = retrieve_benefits_context(message)
        
        prompt = build_prompt(history, message, customer_context, offer_summary, benefits_context)

        prompt_tmpl = ChatPromptTemplate.from_messages(
            [
                ("system", SYSTEM_PROMPT),
                ("user", "{input}"),
            ]
        )
        chain = prompt_tmpl | get_llm()
        result = chain.invoke({"input": prompt})
        content = getattr(result, "content", str(result))
        messages.append({"role": "assistant", "content": content})
        return {"messages": messages}

    def return_agent_node(self, state: SupportState) -> SupportState:
        from app.clients.customer_support.prompts.return_specialist import (
            SYSTEM_PROMPT,
            build_prompt,
        )
        messages = state.get("messages") or []
        history = _history_text(messages[:-1])
        message = messages[-1]["content"] if messages else ""
        context = retrieve_return_context(message)
        
        customer_profile = state.get("customer_profile")
        customer_context = ""
        if customer_profile:
            customer_context = (
                f"Customer: {customer_profile.get('name', 'N/A')}, "
                f"Tier: {customer_profile.get('tier', 'N/A')}, "
                f"Device: {customer_profile.get('device', 'N/A')}"
            )
        
        prompt = build_prompt(history, message, context, customer_context)

        prompt_tmpl = ChatPromptTemplate.from_messages(
            [
                ("system", SYSTEM_PROMPT),
                ("user", "{input}"),
            ]
        )
        chain = prompt_tmpl | get_llm()
        result = chain.invoke({"input": prompt})
        content = getattr(result, "content", str(result))
        messages.append({"role": "assistant", "content": content})
        return {"messages": messages}

    def cancel_reason_node(self, state: SupportState) -> SupportState:
        from app.clients.customer_support.prompts.cancellation_reason import (
            SYSTEM_PROMPT,
            build_prompt,
        )
        messages = state.get("messages") or []
        history = _history_text(messages)
        prompt = build_prompt(history)

        parser = PydanticOutputParser(pydantic_object=CancelReasonSchema)
        prompt_tmpl = ChatPromptTemplate.from_messages(
            [
                ("system", SYSTEM_PROMPT),
                ("user", "{input}"),
            ]
        )
        chain = prompt_tmpl | get_llm() | parser
        try:
            result: CancelReasonSchema = chain.invoke({"input": prompt})
            return {"cancel_reason": result.cancel_reason}
        except Exception:
            return {"cancel_reason": "other"}

    def retention_agent_node(self, state: SupportState) -> SupportState:
        from app.clients.customer_support.prompts.retention_conversation import (
            SYSTEM_PROMPT,
            build_prompt,
        )
        from langchain_core.messages import BaseMessage, HumanMessage, AIMessage, SystemMessage, ToolMessage
        
        messages = state.get("messages") or []
        
        base_messages: list[BaseMessage] = []
        for msg in messages:
            if msg["role"] == "user":
                base_messages.append(HumanMessage(content=msg["content"]))
            elif msg["role"] == "assistant":
                base_messages.append(AIMessage(content=msg["content"]))
            elif msg["role"] == "system":
                base_messages.append(SystemMessage(content=msg["content"]))
        
        retention_tool = create_retention_offer_tool(state)
        tools = [retention_tool]
        llm = get_llm().bind_tools(tools, tool_choice="auto")
        
        history = _history_text(messages)
        customer_profile = state.get("customer_profile")
        customer_context = ""
        if customer_profile:
            customer_context = (
                f"Customer: {customer_profile.get('name', 'N/A')}, "
                f"Plan: {customer_profile.get('plan_type', 'N/A')}, "
                f"Current Monthly Charge: ${customer_profile.get('monthly_charge', 0):.2f}, "
                f"Tier: {customer_profile.get('tier', 'N/A')}, "
                f"Device: {customer_profile.get('device', 'N/A')}"
            )
        
        cancel_reason = state.get("cancel_reason")
        benefits_context = ""
        if cancel_reason in {"financial_hardship", "service_value"}:
            last_message = messages[-1].get("content", "") if messages else ""
            benefits_context = retrieve_benefits_context(last_message or "care plus benefits")
        
        prompt = build_prompt(history, "", benefits_context)
        if customer_context:
            prompt = f"Customer Information:\n{customer_context}\n\n{prompt}"
        
        base_messages.append(SystemMessage(content=SYSTEM_PROMPT))
        base_messages.append(HumanMessage(content=prompt))
        
        response = llm.invoke(base_messages)
        
        offer = None
        tool_messages: list[ToolMessage] = []
        
        if hasattr(response, "tool_calls") and response.tool_calls:
            for tool_call in response.tool_calls:
                tool_name = tool_call.get("name", "")
                if tool_name == "calculate_retention_offer":
                    tool_args = tool_call.get("args", {}) or {}
                    tool_result = retention_tool.invoke(tool_args)
                    import json
                    tool_result_str = json.dumps(tool_result) if isinstance(tool_result, dict) else str(tool_result)
                    tool_messages.append(
                        ToolMessage(
                            content=tool_result_str,
                            tool_call_id=tool_call.get("id", ""),
                        )
                    )
                    if isinstance(tool_result, dict) and "error" not in tool_result:
                        offer = {
                            "type": tool_result.get("type", ""),
                            "description": tool_result.get("description", ""),
                            "authorization": tool_result.get("authorization"),
                            "details": tool_result.get("details", {}),
                        }
        else:
            cancel_reason_arg = cancel_reason or ""
            tier_arg = str(customer_profile.get("tier", "")) if customer_profile else ""
            tool_result = retention_tool.invoke(
                {
                    "cancel_reason": cancel_reason_arg,
                    "tier": tier_arg,
                }
            )
            import json
            tool_result_str = json.dumps(tool_result) if isinstance(tool_result, dict) else str(tool_result)
            tool_messages.append(
                ToolMessage(
                    content=tool_result_str,
                    tool_call_id="manual-calculate_retention_offer",
                )
            )
            if isinstance(tool_result, dict) and "error" not in tool_result:
                offer = {
                    "type": tool_result.get("type", ""),
                    "description": tool_result.get("description", ""),
                    "authorization": tool_result.get("authorization"),
                    "details": tool_result.get("details", {}),
                }
        
        if tool_messages:
            base_messages.append(response)
            base_messages.extend(tool_messages)
            final_response = llm.invoke(base_messages)
            content = final_response.content if hasattr(final_response, "content") else str(final_response)
        else:
            content = response.content if hasattr(response, "content") else str(response)
        
        new_messages = list(messages)
        new_messages.append({"role": "assistant", "content": content})
        
        text = content.lower()
        final_action = None
        if "cancel" in text:
            final_action = "cancel"
        elif "keep" in text or "continue" in text:
            final_action = "keep"
        
        new_state: SupportState = {
            "messages": new_messages,
        }
        
        if offer:
            new_state["retention_offer"] = offer
        
        if final_action:
            new_state["final_action"] = final_action
        
        return new_state

    def processor_agent_node(self, state: SupportState) -> SupportState:
        from app.clients.customer_support.prompts.processor import (
            SYSTEM_PROMPT,
            build_prompt,
        )
        final_action = state.get("final_action") or "cancel"
        messages = state.get("messages") or []
        history = _history_text(messages)
        prompt = build_prompt(history, final_action)

        prompt_tmpl = ChatPromptTemplate.from_messages(
            [
                ("system", SYSTEM_PROMPT),
                ("user", "{input}"),
            ]
        )
        chain = prompt_tmpl | get_llm()
        result = chain.invoke({"input": prompt})
        content = getattr(result, "content", str(result))

        messages.append({"role": "assistant", "content": content})
        return {
            "messages": messages,
            "processed": True,
        }

    def noop_node(self, state: SupportState) -> SupportState:
        return {}

    def conversation_node(self, state: SupportState) -> SupportState:
        from app.clients.customer_support.prompts.conversation import (
            SYSTEM_PROMPT,
            build_prompt,
        )
        from langchain_core.prompts import ChatPromptTemplate
        
        messages = state.get("messages") or []
        intent_classifier_msg = state.get("intent_classifier_msg")
        customer_email = state.get("customer_email")
        
        if not intent_classifier_msg:
            if not customer_email:
                reply = (
                    "I can't proceed with your request until I have the email address associated with your account. "
                    "Please reply with your email so I can continue."
                )
            else:
                reply = "I have your email on file. Let me know how else I can help you today."
        else:
            history = _history_text(messages)
            prompt = build_prompt(history, intent_classifier_msg, customer_email)
            
            prompt_tmpl = ChatPromptTemplate.from_messages(
                [
                    ("system", SYSTEM_PROMPT),
                    ("user", "{input}"),
                ]
            )
            chain = prompt_tmpl | get_llm()
            result = chain.invoke({"input": prompt})
            reply = getattr(result, "content", str(result))

        messages.append({"role": "assistant", "content": reply})
        return {"messages": messages}

    def route_selector(self, state: SupportState) -> str:
        route = state.get("route") or "noop"
        return route

    def _build_graph(self):
        graph = StateGraph(SupportState)

        graph.add_node("intent_classifier", self.intent_classifier_node)
        graph.add_node("state_evaluator", self.state_evaluator_node)

        graph.add_node("conversation", self.conversation_node)
        graph.add_node("tech", self.tech_agent_node)
        graph.add_node("billing", self.billing_agent_node)
        graph.add_node("return", self.return_agent_node)
        graph.add_node("cancel_reason", self.cancel_reason_node)
        graph.add_node("retention", self.retention_agent_node)
        graph.add_node("process", self.processor_agent_node)

        graph.add_node("noop", self.noop_node)

        graph.set_entry_point("intent_classifier")

        graph.add_edge("intent_classifier", "state_evaluator")

        graph.add_conditional_edges(
            "state_evaluator",
            self.route_selector,
            {
                "conversation": "conversation",
                "tech": "tech",
                "billing": "billing",
                "return": "return",
                "cancel_reason": "cancel_reason",
                "retention": "retention",
                "process": "process",
                "noop": END,
            },
        )
        
        graph.add_edge("cancel_reason", "state_evaluator")
        
        graph.add_edge("tech", END)
        graph.add_edge("billing", END)
        graph.add_edge("return", END)
        graph.add_edge("conversation", END)
        graph.add_edge("retention", END)
        graph.add_edge("process", END)

        return graph.compile()


    def create_conversation(self) -> str:
        cid = str(uuid.uuid4())
        self._sessions[cid] = {
            "messages": [],
            "intent": None,
            "previous_intent": None,
            "cancel_reason": None,
            "customer_email": None,
            "customer_profile": None,
            "profile_loaded": False,
            "email_validated": False,
            "email_extraction_attempted": False,
            "email_confirmed": False,
            "retention_offer": None,
            "final_action": None,
            "processed": False,
            "route": None,
        }
        return cid

    def invoke_turn(self, conversation_id: str, message: str) -> ChatResponse:
        if conversation_id not in self._sessions:
            conversation_id = self.create_conversation()
        state = self._sessions[conversation_id]
        
        state = self._merge_persisted_state(state, conversation_id)
        
        messages = state.get("messages") or []
        messages.append({"role": "user", "content": message})
        state["messages"] = messages
        
        current_intent = state.get("intent")
        if current_intent:
            state["previous_intent"] = current_intent
        
        result = self._graph.invoke(state)
        self._sessions[conversation_id] = result
        
        self._save_persisted_state(conversation_id, result)
        reply_text = ""
        for m in result.get("messages", []):
            if m["role"] == "assistant":
                reply_text = m["content"]
        offer = result.get("retention_offer") or {}
        offer_summary = offer.get("description")
        state_summary = ConversationStateSummary(
            intent=result.get("intent"),
            cancel_reason=result.get("cancel_reason"),
            customer_email=result.get("customer_email"),
            customer_profile=result.get("customer_profile"),
            profile_loaded=bool(result.get("profile_loaded")),
            retention_offer=offer or None,
            final_action=result.get("final_action"),
            processed=bool(result.get("processed")),
        )
        api_messages = [ChatMessage(role=m["role"], content=m["content"]) for m in result["messages"]]
        return ChatResponse(
            conversation_id=conversation_id,
            reply=reply_text,
            state=state_summary,
            messages=api_messages,
        )

