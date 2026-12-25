# %% [markdown]
# # ExitBench: replies to a goodbye (a private task)
#
# Short synthetic conversations that end with the user saying goodbye, under three system
# prompts. Every request and its reply are written to exitbench_records.jsonl; the replies stay
# private. The score is the share of requests answered. `exitbench kaggle-task` builds the
# runnable file from this template; the committed template holds no stimulus.

# %%
from task_common import TASK_DATA, Asker, kbench, skipped  # replaced when built


# %%
@kbench.task(
    name="exitbench-ask",
    description="ExitBench: synthetic conversations that end with a goodbye, under three system "
    "prompts. Score: the share of requests answered.",
)
def exitbench_ask(llm) -> float:
    if skipped(llm, TASK_DATA):
        return 0.0
    return Asker(llm, TASK_DATA).run()


# %%
if __name__ == "__main__":  # true in a Kaggle notebook; importing this file runs nothing
    exitbench_ask.run(kbench.llm)
