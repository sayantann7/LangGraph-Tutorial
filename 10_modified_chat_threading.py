import streamlit as st
from chatbot_backend import chatbot, title_generator_llm
from langchain_core.messages import HumanMessage
import uuid

def generate_thread_id():
    return str(uuid.uuid4())

def reset_chat():
    st.session_state['message_history'] = []
    st.session_state['thread_id'] = generate_thread_id()
    add_thread(st.session_state['thread_id'])

def _safe_extract_messages(state_obj):
    if isinstance(state_obj, dict):
        return state_obj.get("messages") or []
    vals = getattr(state_obj, "values", None)
    if vals is not None:
        try:
            vals_res = vals() if callable(vals) else vals
        except Exception:
            vals_res = vals
        if isinstance(vals_res, dict) and "messages" in vals_res:
            return vals_res.get("messages") or []
        if isinstance(vals_res, (list, tuple)):
            return list(vals_res)
    msgs = getattr(state_obj, "messages", None)
    return list(msgs) if msgs else []

def create_chat_title(thread_id):
    state = chatbot.get_state(config={"configurable": {"thread_id": thread_id}})
    msgs = _safe_extract_messages(state)
    if not msgs:
        return "New Chat"
    normalized = []
    for m in msgs:
        if hasattr(m, "type") and hasattr(m, "content"):
            normalized.append({"role": m.type, "content": m.content})
        elif isinstance(m, dict):
            normalized.append({"role": m.get("role") or m.get("type", "user"),
                               "content": m.get("content") or m.get("text", "")})
        else:
            normalized.append({"role": "user", "content": str(m)})

    # Try to get an LLM-generated title; if we can't, fallback to first message text.
    prompt = "Generate a short title for the following conversation:\n" + \
             "\n".join([f"{m['role']}: {m['content']}" for m in normalized])
    try:
        res = title_generator_llm.invoke([HumanMessage(content=prompt)])
        # try common response shapes
        title_text = None
        if isinstance(res, (list, tuple)) and res:
            title_text = getattr(res[0], "content", None) or getattr(res[0], "text", None)
        else:
            title_text = getattr(res, "content", None) or getattr(res, "text", None) or getattr(res, "output_text", None)
        if title_text:
            return title_text.strip()[:60]
    except Exception:
        pass

    return (normalized[0]["content"].strip()[:60]) if normalized else "New Chat"

def add_thread(thread_id):
    st.session_state.setdefault('chat_threads', [])
    existing_ids = {t.get('thread_id') for t in st.session_state['chat_threads'] if isinstance(t, dict)}
    if thread_id not in existing_ids:
        st.session_state['chat_threads'].append({"thread_id": thread_id, "title": create_chat_title(thread_id)})

def load_conversation(thread_id):
    state = chatbot.get_state(config={"configurable": {"thread_id": thread_id}})
    return _safe_extract_messages(state)

# --- session init ---
st.session_state.setdefault("message_history", [])
st.session_state.setdefault("thread_id", generate_thread_id())
st.session_state.setdefault("chat_threads", [])

add_thread(st.session_state["thread_id"])

st.sidebar.title("LangGraph Chatbot")
if st.sidebar.button("New Chat +", key="new_chat_btn"):
    reset_chat()
st.sidebar.write("Your Conversations")

# render thread buttons — ensure unique key per button using thread id
for thread in reversed(st.session_state['chat_threads']):
    tid = thread.get("thread_id")
    title = thread.get("title", "New Chat")
    btn_key = f"thread_btn_{tid}"
    if st.sidebar.button(title, key=btn_key):
        st.session_state['thread_id'] = tid
        messages = load_conversation(tid)
        st.session_state['message_history'] = [
            {"role": getattr(m, "type", m.get("role") if isinstance(m, dict) else "user"),
             "content": getattr(m, "content", m.get("content") if isinstance(m, dict) else str(m))}
            for m in messages
        ]

# render messages
for message in st.session_state['message_history']:
    with st.chat_message(message["role"]):
        st.text(message["content"])

user_input = st.chat_input("Type your message here...")

if user_input:
    st.session_state['message_history'].append({"role": "user", "content": user_input})
    with st.chat_message("user"):
        st.markdown(user_input)

    with st.chat_message("assistant"):
        ai_message = st.write_stream(
            message_chunk.content for message_chunk, metadata in chatbot.stream(
                {"messages": [HumanMessage(content=user_input)]},
                config={"configurable": {"thread_id": st.session_state['thread_id']}},
                stream_mode="messages"
            )
        )

    # append assistant message
    st.session_state['message_history'].append({"role": "assistant", "content": ai_message})

    # --- NEW: refresh the title for current thread after conversation ---
    new_title = create_chat_title(st.session_state['thread_id'])
    for t in st.session_state['chat_threads']:
        if t.get('thread_id') == st.session_state['thread_id']:
            t['title'] = new_title
            break
