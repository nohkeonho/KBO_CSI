import pandas as pd

# 2단계: 원본 CSV 읽기 및 오류 점검
df = pd.read_csv("kbo_monthly.csv")
print("[원본 데이터 점검]")
print("행과 열 개수:", df.shape)
print("열별 결측치 개수:")
for col, cnt in df.isna().sum().items():
    print(f"  - {col}: {cnt}건")
print("중복 행 개수:", df.duplicated().sum())
print("40타석 미만(기준 미달) 행 개수:", (df["pa"] < 40).sum())


