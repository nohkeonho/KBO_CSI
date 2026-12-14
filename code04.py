import platform
import pandas as pd
import matplotlib.pyplot as plt

# 운영체제별 한글 폰트 자동 설정
plt.rcParams["font.family"] = "AppleGothic" if platform.system() == "Darwin" else "Malgun Gothic"
plt.rcParams["axes.unicode_minus"] = False

result = pd.read_csv("kbo_csi_result.csv")

fig, ax = plt.subplots(figsize=(10, 6))

# 구단별 색상 및 마커 모양 구분 (KIA 레드 / SSG 딥네이비 / 한화 오렌지)
team_styles = {
    "KIA": {"color": "#E6002D", "marker": "o"},
    "SSG": {"color": "#1B365D", "marker": "s"},
    "한화": {"color": "#FF6600", "marker": "^"}
}
highlight = ["김도영", "정준재", "강백호"]

for team, group in result.groupby("team"):
    style = team_styles.get(team, {"color": "#333333", "marker": "o"})
    ax.scatter(
        group["ops_mean"], group["CSI"],
        label=team,
        color=style["color"],
        marker=style["marker"],
        s=95, alpha=0.9, edgecolors="white", linewidth=1
    )

# 선수 이름 라벨 표시 (핵심 3인은 굵게 강조)
for _, row in result.iterrows():
    is_key = row["name"] in highlight
    ax.annotate(
        row["name"],
        (row["ops_mean"], row["CSI"]),
        textcoords="offset points", xytext=(0, 8),
        ha="center",
        fontsize=10 if is_key else 9,
        fontweight="bold" if is_key else "normal"
    )

ax.set_title("KBO 타자 월별 OPS와 CSI 분포", fontsize=14, fontweight="bold", pad=14)
ax.set_xlabel("월별 OPS 평균 (기본 득점 생산력)", fontsize=11)
ax.set_ylabel("CSI 지수 (월별 OPS 평균 / 월별 OPS 표준편차)", fontsize=11)
ax.margins(x=0.08, y=0.12)
ax.legend(title="구단", frameon=True)
ax.grid(True, linestyle=":", alpha=0.5)

plt.tight_layout()
plt.savefig("csi_scatter.png", dpi=300, bbox_inches="tight")
plt.show()

