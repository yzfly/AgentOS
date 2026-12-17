from pathlib import Path
import subprocess
import matplotlib.pyplot as plt

values = [21, 35, 29, 48, 54, 45, 72]
fig, ax = plt.subplots(figsize=(8, 4),layout='constrained')
ax.plot(range(1, 8), values, color='#405af0', linewidth=3, marker='o')
ax.fill_between(range(1, 8), values, color='#405af0', alpha=.1)
ax.set(title='Weekly trend · Sample data',xlabel='Day',ylabel='Count')
ax.spines[['top','right']].set_visible(False)
file = Path(__file__).with_name('趋势.png')
fig.savefig(file, dpi=140)
subprocess.run(['agentos', 'open', file], check=True)
