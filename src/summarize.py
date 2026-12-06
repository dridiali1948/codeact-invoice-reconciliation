import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

df = pd.read_csv("benchmark/benchmark_results.csv")

summary = df.groupby("style").agg(
    accuracy=("correct", "mean"), avg_steps=("steps", "mean"), avg_latency_s=("latency_s", "mean")).round(2)
print("=== SUMMARY BY STYLE ===")
print(summary)
print("\n=== BY LEVEL ===")
print(df.groupby(["level", "style"]).agg(accuracy=("correct", "mean"), steps=("steps", "mean"),
                                         latency_s=("latency_s", "mean")).round(2))
print("\n=== FIRST ROWS OF benchmark_results.csv ===")
print(df.head(8).to_string(index=False, columns=["task", "level", "style", "correct", "steps", "latency_s"]))

order = ["easy", "medium", "hard"]
fig, axes = plt.subplots(1, 3, figsize=(15, 4.5))
for ax, (col, title, ylab) in zip(axes, [("latency_s", "Average latency by level", "seconds"),
                                          ("steps", "Average agent steps by level", "steps"),
                                          ("correct", "Accuracy by level", "fraction correct")]):
    df.groupby(["level", "style"])[col].mean().unstack().reindex(order).plot(kind="bar", ax=ax, rot=0)
    ax.set_title(title); ax.set_xlabel("task difficulty"); ax.set_ylabel(ylab); ax.legend(title="agent style")
plt.tight_layout()
plt.savefig("benchmark/benchmark_chart.png", dpi=150)
print("\nChart saved to benchmark/benchmark_chart.png")