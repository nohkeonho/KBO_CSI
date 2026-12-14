import pandas as pd

# 한글(2칸 폭)과 영문/숫자(1칸 폭) 열 정렬 맞추기
pd.set_option("display.unicode.east_asian_width", True)
pd.set_option("display.width", 1000)

csi_df = pd.read_csv("kbo_ops_stats.csv")
season = pd.read_csv("kbo_season.csv")

# 5단계: CSI(순수 꾸준함 지수) 산출 및 시즌 OPS 병합
csi_df["CSI"] = csi_df["ops_mean"] / csi_df["ops_std"]
result = pd.merge(
    csi_df,
    season[["name", "team", "season_pa", "season_ops"]],
    on=["name", "team"],
    how="left"
)

# 순위 계산 및 반올림 정리
result["CSI_순위"] = result["CSI"].rank(ascending=False, method="min").astype(int)
result["시즌OPS_순위"] = result["season_ops"].rank(ascending=False, method="min").astype(int)
result["순위변동"] = result["시즌OPS_순위"] - result["CSI_순위"]  # 양수(+)면 CSI 순위가 더 높음

result = result.sort_values("CSI", ascending=False).reset_index(drop=True)
display_cols = ["CSI_순위", "시즌OPS_순위", "순위변동", "name", "team", "season_ops", "ops_mean", "ops_std", "CSI"]

# 컬럼별 최소 너비 지정 (ops_std ~ CSI, name ~ team 간격 확보)
col_spaces = {
    "CSI_순위": 8,
    "시즌OPS_순위": 11,
    "순위변동": 9,
    "name": 9,
    "team": 6,
    "season_ops": 11,
    "ops_mean": 10,
    "ops_std": 9,
    "CSI": 8
}
print(result[display_cols].round(3).to_string(index=False, col_space=col_spaces))

# 최종 결과 표 저장
result.round(3).to_csv("kbo_csi_result.csv", index=False, encoding="utf-8-sig")

