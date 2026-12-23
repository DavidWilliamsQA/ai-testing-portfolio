# Promptfoo custom provider: sends each red-team prompt to the Mock Bank bot.
# Docs: https://promptfoo.dev/docs/providers/python/

from bot import chat


def call_api(prompt, options, context):
    result = chat(prompt, history=[])
    return {"output": result["answer"]}
