"""'#' - ask a question, see the answer below (like ChatGPT in the terminal)."""

from asst import ui

SYSTEM = (
    "You are an assistant in the user's terminal. Be brief and concrete. "
    "If the answer is a command, put it on its own line. "
    "Reply in the language the user writes in.\n\n{context}"
)


def run(query, ctx, session, llm) -> int:
    if not query:
        ui.info("Type a question after '#', e.g.: # find large files")
        return 0
    messages = [
        {"role": "system", "content": SYSTEM.format(context=ctx.describe())},
        *session.messages(),
        {"role": "user", "content": query},
    ]
    answer = ui.stream_answer(llm.stream(messages), model=llm.name)
    session.add("user", query)
    session.add("assistant", answer)
    return 0
