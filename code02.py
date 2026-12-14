import pandas as pd

df = pd.read_csv("kbo_monthly.csv")
before_rows = len(df)
before_players = df["name"].nunique()

# 1) 결측치 제거 및 월간 40타석 이상 필터링
df_clean = df.dropna(subset=["ops"]).copy()
df_clean = df_clean[df_clean["pa"] >= 40].copy()

# 2) 유효 기록이 5개월 이상인 선수만 유지 (2달 이상 pa < 40 선수 제외)
valid_counts = df_clean.groupby("name")["month"].count()
valid_players = valid_counts[valid_counts >= 5].index
df_clean = df_clean[df_clean["name"].isin(valid_players)].copy()

# 정제된 CSV 저장
df_clean.to_csv("kbo_monthly_clean.csv", index=False, encoding="utf-8-sig")

print(f"정제 전: {before_rows}행 ({before_players}명)")
print(f"정제 후: {len(df_clean)}행 ({df_clean['name'].nunique()}명)")
print("구단별 남은 인원:", df_clean.groupby("team")["name"].nunique().to_dict())

