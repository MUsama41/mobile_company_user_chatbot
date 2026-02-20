import streamlit as st
import requests
import os

# Configuration
API_URL = os.getenv("API_URL", "http://api:8000")

st.set_page_config(page_title="Customer Support AI", page_icon="🤖", layout="centered")

# Custom CSS for premium look
st.markdown("""
<style>
    .stApp {
        background-color: #0f172a;
        color: #f8fafc;
    }
    .chat-bubble {
        padding: 12px 18px;
        border-radius: 18px;
        margin-bottom: 10px;
        max-width: 80%;
    }
    .user-bubble {
        background-color: #334155;
        margin-left: auto;
        border-bottom-right-radius: 4px;
    }
    .assistant-bubble {
        background: linear-gradient(135deg, #4f46e5, #7c3aed);
        margin-right: auto;
        border-bottom-left-radius: 4px;
    }
    h1 {
        font-family: 'Outfit', sans-serif;
        background: linear-gradient(to right, #818cf8, #c084fc);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        font-size: 2.5rem !important;
        font-weight: 700 !important;
        text-align: center;
        margin-bottom: 2rem !important;
    }
</style>
""", unsafe_allow_html=True)

st.markdown("<h1>Customer Support AI</h1>", unsafe_allow_html=True)

# Initialize session state
if "messages" not in st.session_state:
    st.session_state.messages = []
if "conversation_id" not in st.session_state:
    st.session_state.conversation_id = None

# Reset chat function
def reset_chat():
    st.session_state.messages = []
    st.session_state.conversation_id = None
    st.rerun()

# Sidebar for controls
with st.sidebar:
    st.title("Settings")
    if st.button("New Chat", use_container_width=True):
        reset_chat()
    st.divider()
    st.info("This is a simplified AI customer support agent.")

# Display chat messages
for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

# Chat input
if prompt := st.chat_input("How can I help you today?"):
    # Add user message
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    # Call API
    try:
        if not st.session_state.conversation_id:
            # Start chat
            resp = requests.post(f"{API_URL}/chat/start")
            if resp.status_code == 200:
                data = resp.json()
                st.session_state.conversation_id = data.get("conversation_id")
                # if data.get("reply"):
                #     st.session_state.messages.append({"role": "assistant", "content": data["reply"]})
        
        # Turn
        with st.chat_message("assistant"):
            with st.spinner("Thinking..."):
                resp = requests.post(
                    f"{API_URL}/chat/turn",
                    json={"conversation_id": st.session_state.conversation_id, "message": prompt}
                )
                if resp.status_code == 200:
                    data = resp.json()
                    reply = data.get("reply", "I'm sorry, I couldn't process that.")
                    st.markdown(reply)
                    st.session_state.messages.append({"role": "assistant", "content": reply})
                    if data.get("conversation_id"):
                        st.session_state.conversation_id = data["conversation_id"]
                else:
                    st.error(f"Error: {resp.status_code}")
    except Exception as e:
        st.error(f"Failed to connect to AI Service: {e}")
