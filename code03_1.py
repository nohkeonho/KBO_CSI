import pandas as pd

# 한글(2칸 폭)과 영문/숫자(1칸 폭) 열 정렬 맞추기
pd.set_option("display.unicode.east_asian_width", True)

df_clean = pd.read_csv("kbo_monthly_clean.csv")

# 4단계: 선수별 월별 OPS 평균(mean) 및 표준편차(std) 계산
csi_df = (
    df_clean.groupby(["name", "team"], as_index=False)
    .agg(
        valid_months=("month", "count"),
        ops_mean=("ops", "mean"),
        ops_std=("ops", "std")
    )
)

# 기초 통계 결과 저장 및 상위 5명 미리보기 출력
csi_df.to_csv("kbo_ops_stats.csv", index=False, encoding="utf-8-sig")
print(csi_df.round(3).head(5).to_string(index=False))


