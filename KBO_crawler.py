# =====================================================================
#  KBO 기록실 월별 타자 기록 크롤러 (SSG / KIA / 한화)
# =====================================================================
#
#  [이 프로그램이 하는 일]
#  KBO 공식 홈페이지 > 기록실 > 타자 > 기본기록 페이지에서
#  '경기상황별1 = 월별' 필터를 걸어 구단별·월별 타자 기록을 모은다.
#
#  [왜 페이지를 두 개 읽나?]
#  - Basic1.aspx : PA(타석), G(경기) 등 "기본" 기록 → 여기에 PA가 있음
#  - Basic2.aspx : OBP, SLG, OPS 등 "세부" 기록   → 여기에 OPS가 있음
#  우리 프로젝트는 PA와 OPS가 둘 다 필요하므로, 두 표를 읽은 뒤
#  선수 고유번호(playerId)를 기준으로 합친다. (SQL의 JOIN과 같은 개념)
#
#  [사이트의 월 구분 주의]
#  KBO 사이트의 월 옵션은 '3~4월', '5월', '6월', '7월', '8월', '9월 이상' 이다.
#  → CSV의 month=4 는 실제로 3~4월 합산, month=9 는 9~10월 합산 기록이다.
#
#  [출력 파일]
#  1) kbo_monthly_raw.csv : 3개 구단 모든 타자 x 4~9월 원본 데이터
#  2) kbo_season.csv      : 3개 구단 타자의 시즌 PA / OPS (발표 비교용)
#  3) kbo_monthly.csv     : 프로젝트 양식 (id, name, team, month, ops, pa)
#                           구단별 시즌 타석 상위 10명 x 6개월 = 180행
#
#  [실행 준비]
#  pip install -U selenium beautifulsoup4 pandas webdriver-manager
# =====================================================================

import re      # 정규표현식: 문자열에서 패턴(숫자, playerId 등)을 찾을 때 사용
import time    # time.sleep()으로 요청 사이에 쉬는 시간을 줄 때 사용

import pandas as pd                 # 표 형태 데이터(DataFrame) 처리
from bs4 import BeautifulSoup       # HTML을 파싱(구조 분석)해서 원하는 태그를 꺼냄
from selenium import webdriver      # 실제 브라우저를 코드로 조종
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.by import By                       # 요소 찾는 방식 (TAG_NAME, XPATH 등)
from selenium.webdriver.support import expected_conditions as EC  # "~할 때까지 기다려" 조건 모음
from selenium.webdriver.support.ui import Select, WebDriverWait   # 드롭다운 조작 / 명시적 대기


# =====================================================================
#  1. 설정값
#  - 코드 곳곳에 숫자·문자를 직접 쓰지 않고 맨 위에 모아두면
#    시즌이나 팀을 바꿀 때 여기만 고치면 된다. (하드코딩 방지)
# =====================================================================
SEASON = "2026"                 # 수집할 시즌 (드롭다운에 보이는 글자 그대로)
SERIES = "KBO 정규시즌"          # 시범경기·포스트시즌 제외
TEAMS = ["SSG", "KIA", "한화"]   # 사이트 표기 그대로 써야 함 ('기아'로 쓰면 못 찾음)
MONTHS = [4, 5, 6, 7, 8, 9]     # 4 → '3~4월', 9 → '9월 이상' 옵션으로 연결됨
PLAYERS_PER_TEAM = 10           # 구단별로 분석할 선수 수 (시즌 타석 많은 순)
HEADLESS = True                 # True: 브라우저 창 없이 실행 / False: 창을 띄워 동작을 눈으로 확인
DELAY = 1.0                     # 페이지 이동 후 쉬는 시간(초). 서버에 부담을 주지 않기 위한 예의

BASE = "https://www.koreabaseball.com/Record/Player/HitterBasic"
URL_BASIC1 = f"{BASE}/Basic1.aspx"   # PA가 있는 페이지
URL_BASIC2 = f"{BASE}/Basic2.aspx"   # OPS가 있는 페이지

# XPath: HTML 안에서 요소 위치를 가리키는 주소 문법
# "헤더(th)에 '선수명'이라는 글자가 들어 있는 table" = 우리가 읽을 기록 표
RESULT_TABLE_XPATH = "//table[.//th[contains(normalize-space(.), '선수명')]]"

# '5월', '3~4월', '9월 이상' 처럼 "숫자 + 월"이 들어 있는 글자를 찾는 패턴
#  \d+  : 숫자 1개 이상
#  \s*  : 공백 0개 이상
MONTH_TEXT = re.compile(r"\d+\s*월")


# =====================================================================
#  2. 브라우저(드라이버) 실행
#  - Selenium은 '드라이버'라는 중간 프로그램을 통해 브라우저를 조종한다.
#  - 환경마다 드라이버 설치가 실패할 수 있으므로 3가지 방법을 차례로 시도한다.
# =====================================================================
def make_driver():
# 크롬(자동) → 크롬(webdriver-manager) → 엣지 순으로 시도해서 브라우저를 띄운다.

    def common(opts):
# 크롬·엣지 공통 옵션을 붙여주는 작은 도우미 함수
        if HEADLESS:
            opts.add_argument("--headless=new")      # 창 없이 실행
        opts.add_argument("--window-size=1400,1000")  # 창 크기 (작으면 표가 잘릴 수 있음)
        opts.add_argument("--lang=ko-KR")             # 한국어 페이지로 받기
        return opts

    errors = []  # 실패한 방법과 이유를 모아두었다가 마지막에 한꺼번에 보여줌

    # (1) Selenium 4.6+ 내장 'Selenium Manager'가 드라이버를 자동으로 받아옴
    try:
        return webdriver.Chrome(options=common(webdriver.ChromeOptions()))
    except Exception as e:
        errors.append(f"Chrome(자동): {e.__class__.__name__}")

    # (2) webdriver-manager 라이브러리로 드라이버를 직접 내려받음
    #     import를 함수 안에서 하는 이유: 이 라이브러리가 없어도 (1)이나 (3)은 동작하게 하려고
    try:
        from selenium.webdriver.chrome.service import Service
        from webdriver_manager.chrome import ChromeDriverManager
        return webdriver.Chrome(service=Service(ChromeDriverManager().install()),
                                options=common(webdriver.ChromeOptions()))
    except Exception as e:
        errors.append(f"Chrome(webdriver-manager): {e.__class__.__name__}")

    # (3) 윈도우에 기본 설치된 엣지 (크롬과 같은 엔진이라 결과가 동일)
    try:
        return webdriver.Edge(options=common(webdriver.EdgeOptions()))
    except Exception as e:
        errors.append(f"Edge: {e.__class__.__name__}")

    # 세 방법 모두 실패하면 원인을 모아서 알려줌
    raise RuntimeError("브라우저 드라이버를 띄우지 못했습니다 → " + " / ".join(errors))


def wait_table(driver, timeout=15):
# 기록 표가 화면에 나타날 때까지 최대 timeout초 기다린다.
# time.sleep(5)처럼 무작정 기다리는 대신, 조건이 충족되면 바로 다음으로 넘어가서 빠르고 안정적이다.
    return WebDriverWait(driver, timeout).until(
        EC.presence_of_element_located((By.XPATH, RESULT_TABLE_XPATH))
    )


# =====================================================================
#  3. 드롭다운(select) 조작
#  - KBO 기록실은 ASP.NET으로 만들어져 있어서, 드롭다운을 바꿀 때마다
#    페이지가 서버로 다시 전송(PostBack)되고 새 화면이 그려진다.
#  - 그래서 URL만 바꿔서는 월별 데이터를 얻을 수 없고, 직접 선택해야 한다.
# =====================================================================
def find_select(driver, predicate):
# 페이지의 모든 <select> 중에서, 옵션 글자 목록이 조건(predicate)을 만족하는 것을 찾는다.

# 왜 id로 찾지 않나?
#   ASP.NET이 자동으로 만드는 id(예: cphContents_..._ddlTeam)는 길고, 사이트 개편 때 바뀌기 쉽다.
#   대신 'KIA와 LG가 들어 있는 드롭다운 = 팀 선택'처럼 내용으로 찾으면 더 튼튼하다.
# predicate: 옵션 글자 리스트를 받아 True/False를 돌려주는 함수 (lambda로 넘김)
    
    for el in driver.find_elements(By.TAG_NAME, "select"):
        texts = [o.text.strip() for o in Select(el).options]
        if predicate(texts):
            return el
    return None


def dump_selects(driver):
# 디버깅용: 페이지에 있는 모든 드롭다운과 옵션(앞 15개)을 출력한다.
    for i, el in enumerate(driver.find_elements(By.TAG_NAME, "select")):
        print(i, el.get_attribute("id"), [o.text.strip() for o in Select(el).options][:15])


def choose(driver, predicate, pick, label):
# """드롭다운 하나를 찾아서 값을 고른다.

# predicate : 어떤 드롭다운인지 알아보는 조건
# pick      : 옵션 글자 목록을 받아, 그중 선택할 글자를 돌려주는 함수
# label     : 오류 메시지에 쓸 이름 (예: '팀', '4월')

    el = find_select(driver, predicate)
    if el is None:
        dump_selects(driver)  # 어떤 드롭다운이 있었는지 보여줘야 원인을 찾을 수 있음
        raise RuntimeError(f"[{label}] 드롭다운을 찾지 못했습니다. 위 옵션 목록을 확인하세요.")

    sel = Select(el)
    texts = [o.text.strip() for o in sel.options]
    target = pick(texts)
    if target is None:
        raise RuntimeError(f"[{label}] 선택할 옵션이 없습니다. 옵션: {texts}")

    # 이미 선택돼 있는 값을 다시 고르면 PostBack이 일어나지 않는다.
    # 그 상태에서 아래의 '사라질 때까지 기다리기'를 하면 10초를 헛되이 기다리므로 바로 종료.
    if sel.first_selected_option.text.strip() == target:
        return

    sel.select_by_visible_text(target)

    # PostBack이 끝나면 기존 드롭다운 요소는 새 요소로 교체되어 '낡은(stale)' 상태가 된다.
    # → 낡아질 때까지 기다리면 "새 화면이 그려졌다"는 신호로 쓸 수 있다.
    try:
        WebDriverWait(driver, 10).until(EC.staleness_of(el))
    except TimeoutException:
        pass  # PostBack 없이 값만 바뀌는 드롭다운이면 여기로 옴 → 그냥 진행
    wait_table(driver)
    time.sleep(DELAY)


def month_option(texts, month):
# """원하는 월(4~9)이 포함된 옵션 글자를 찾아 돌려준다.

# 사이트 옵션 : ['경기상황별2', '3~4월', '5월', '6월', '7월', '8월', '9월 이상']
# 해석 방법   : 글자에서 숫자를 모두 뽑아 [처음 숫자 ~ 마지막 숫자]를 범위로 본다.
#     '3~4월'   → 숫자 [3, 4] → 3~4월
#     '5월'     → 숫자 [5]    → 5~5월
#     '9월 이상' → 숫자 [9]    → '이상'이 있으니 9~12월
# 예) month=4 → '3~4월', month=9 → '9월 이상'

    for x in texts:
        nums = [int(n) for n in re.findall(r"\d+", x)]  # 글자 속 숫자를 모두 추출
        if not nums or "월" not in x:                   # '경기상황별2' 같은 안내 문구는 건너뜀
            continue
        lo, hi = nums[0], nums[-1]
        if "이상" in x:
            hi = 12
        if lo <= month <= hi:
            return x
    return None


def apply_filters(driver, url, team, month=None):
# """페이지를 새로 열고 시즌 → 시리즈 → 팀 → (월별 → 월) 순서로 필터를 건다.
# month=None이면 월 필터 없이 '시즌 전체' 기록을 본다.
# 왜 매번 페이지를 새로 여나?
#   한 페이지에서 조건만 계속 바꾸면 이전 조건이 남아 엉뚱한 표를 읽을 위험이 있다.
#   조금 느리더라도 매번 깨끗한 상태에서 시작하는 것이 안전하다.
    
    driver.get(url)
    wait_table(driver)

    # 순서가 중요하다: 상위 조건(시즌)을 바꾸면 하위 조건이 초기화될 수 있으므로 위에서부터 차례로.
    choose(driver, lambda t: SEASON in t, lambda t: SEASON, "시즌")
    choose(driver, lambda t: SERIES in t, lambda t: SERIES, "시리즈")
    # 팀 드롭다운 판별: 원하는 팀과 'LG'가 함께 들어 있으면 팀 목록으로 본다.
    choose(driver, lambda t: team in t and "LG" in t, lambda t: team, "팀")

    if month is not None:
        # 경기상황별1에서 '월별'을 고르면, 경기상황별2에 월 목록이 새로 나타난다.
        choose(driver, lambda t: "월별" in t, lambda t: "월별", "경기상황별1")
        choose(
            driver,
            # '월'이 붙은 옵션이 3개 이상 있는 드롭다운 = 월 선택 드롭다운
            lambda t: sum(bool(MONTH_TEXT.search(x)) for x in t) >= 3,
            lambda t: month_option(t, month),
            f"{month}월",
        )


# =====================================================================
#  4. 표 읽기 & 페이지 넘기기
# =====================================================================
def parse_table(html):
# HTML에서 '선수명' 헤더가 있는 기록 표를 찾아 dict 리스트로 바꾼다.
# 결과 예: [{'순위': '1', '선수명': '김도영', '팀명': 'KIA', 'PA': '110', ..., 'player_id': '52605'}, ...]
    
    soup = BeautifulSoup(html, "html.parser")
    for table in soup.find_all("table"):
        headers = [th.get_text(strip=True) for th in table.select("thead th")]
        if "선수명" not in headers:
            continue  # 기록 표가 아니면 다음 표로

        rows = []
        for tr in table.select("tbody tr"):
            tds = tr.find_all("td")
            # 칸 수가 헤더와 다르면 '데이터가 존재하지 않습니다' 같은 안내 행이므로 제외
            if len(tds) != len(headers):
                continue
            # zip: 헤더와 칸을 짝지어 {'선수명': '김도영', ...} 형태로 만든다
            row = {h: td.get_text(strip=True) for h, td in zip(headers, tds)}

            # 선수 이름의 링크 주소에 들어 있는 playerId를 뽑는다.
            # 이름은 동명이인이 있을 수 있지만 playerId는 선수마다 유일하다.
            a = tr.find("a", href=re.compile(r"playerId=\d+"))
            row["player_id"] = re.search(r"playerId=(\d+)", a["href"]).group(1) if a else None
            rows.append(row)
        return rows
    return []  # 기록 표를 못 찾으면 빈 리스트


def scrape_all_pages(driver):
# 현재 조건의 표를 1페이지부터 마지막 페이지까지 모두 읽는다.
    rows = parse_table(driver.page_source)  # 1페이지는 이미 열려 있음
    done = {1}                              # 읽은 페이지 번호 (set: 중복 없는 집합)

    while True:
        # 하단 페이지 번호 링크(1, 2, 3 ...) 중 숫자인 것만 모은다 ('이전', '다음' 제외)
        nums = []
        for a in driver.find_elements(By.CSS_SELECTOR, ".paging a"):
            txt = a.text.strip()
            if txt.isdigit():
                nums.append(int(txt))

        remaining = sorted(n for n in nums if n not in done)
        if not remaining:
            break  # 더 읽을 페이지가 없으면 종료

        n = remaining[0]
        old_table = driver.find_element(By.XPATH, RESULT_TABLE_XPATH)
        driver.find_element(By.XPATH, f"//*[contains(@class,'paging')]//a[normalize-space()='{n}']").click()

        # 드롭다운과 같은 원리: 옛 표가 사라지면 새 페이지가 그려진 것
        try:
            WebDriverWait(driver, 10).until(EC.staleness_of(old_table))
        except TimeoutException:
            pass
        wait_table(driver)
        time.sleep(DELAY)

        rows += parse_table(driver.page_source)
        done.add(n)
    return rows


def to_num(series):
# '1,005' → 1005, '-' 또는 '' → NaN(빈 값) 으로 바꿔 숫자 계산이 가능하게 한다.
# errors='coerce' : 숫자로 못 바꾸는 값은 오류 대신 NaN으로 처리
    cleaned = series.astype(str).str.replace(",", "").replace({"-": None, "": None})
    return pd.to_numeric(cleaned, errors="coerce")


def require_cols(df, cols, label):
# 필요한 열이 표에 다 있는지 확인한다.
# 없으면 '실제로 어떤 열이 있었는지'를 함께 보여줘서 원인을 바로 알 수 있게 한다.
# (pandas 기본 KeyError는 없는 열만 알려줘서 디버깅이 어렵다)
    missing = [c for c in cols if c not in df.columns]
    if missing:
        raise KeyError(f"[{label}] 표에 {missing} 열이 없습니다. 실제 열: {list(df.columns)}")


def calc_ops(df, use_sf=True):
# 기본 기록으로 OPS를 직접 계산한다. (월별 필터에서는 사이트가 OPS 열을 안 보여주기 때문)

# 출루율(OBP) = (안타 + 볼넷 + 몸에 맞는 볼) / (타수 + 볼넷 + 몸에 맞는 볼 + 희생플라이)
# 장타율(SLG) = 루타 / 타수
#     루타(TB) = 안타 + 2루타 + 3루타x2 + 홈런x3
#     (단타 1루, 2루타 2루 ... 를 '안타 1개씩은 이미 셌다'고 보고 추가분만 더한 식)
# OPS = OBP + SLG

# [희생플라이(SF)가 없을 때 - use_sf=False]
# 타석(PA) = 타수 + 볼넷 + 사구 + 희생플라이 + 희생번트(SAC) 이므로
# OBP 분모를 PA로 대신 쓰면 '희생번트 개수만큼' 분모가 커져 OBP가 아주 약간 낮게 나온다.
# 한 달에 희생번트는 보통 0~2개라서 차이는 작고, 그 크기는 시즌 기록으로 검증한다.
# 분모가 0인 경우(타수 0) 0으로 나누면 inf가 되므로, 0을 NaN으로 바꿔 계산 결과도 NaN이 되게 한다.

    tb = df["h"] + df["2b"] + 2 * df["3b"] + 3 * df["hr"]
    if use_sf and "sf" in df.columns:
        obp_den = df["ab"] + df["bb"] + df["hbp"] + df["sf"]   # 공식 정의
    else:
        obp_den = df["pa"]                                     # 근사식
    obp_den = obp_den.replace(0, float("nan"))
    slg_den = df["ab"].replace(0, float("nan"))
    obp = (df["h"] + df["bb"] + df["hbp"]) / obp_den
    slg = tb / slg_den
    return (obp + slg).round(3)


def collect(driver, team, month=None):
# 한 팀·한 달(또는 시즌 전체)의 Basic1 + Basic2를 합쳐 OPS와 PA를 가진 DataFrame을 만든다.

# [월별 필터의 함정]
# 시즌/월별에 따라 사이트가 보여주는 열이 다르다. (실제 확인 결과)
#   - 시즌 Basic1 : PA, AB, H, 2B, 3B, HR, SF  (BB, HBP 없음)   → Basic2에서 BB, HBP, OPS 보충
#   - 월별 Basic1 : PA, AB, H, 2B, 3B, HR, BB, HBP (SF 없음)    → Basic2에 SF가 있으면 보충
# 그래서 '일단 Basic1을 읽고, 모자란 열이 있을 때만 Basic2를 읽어 채우는' 방식으로 만든다.
# OPS는 사이트 값 대신 기본 기록으로 직접 계산하고,
# 시즌 기록처럼 사이트 OPS가 있을 때는 계산값과 비교해서 공식을 검증한다.
    
    label = f"{team} {month}월" if month else f"{team} 시즌"

    apply_filters(driver, URL_BASIC1, team, month)
    df = pd.DataFrame(scrape_all_pages(driver))
    if df.empty:  # 해당 조건에 기록이 없으면 빈 표 반환
        return pd.DataFrame()

    # Basic1에 없는 열이 있으면 Basic2에서 보충한다
    extra_wanted = ["BB", "HBP", "SF", "OPS"]
    if any(c not in df.columns for c in extra_wanted):
        apply_filters(driver, URL_BASIC2, team, month)
        b2 = pd.DataFrame(scrape_all_pages(driver))
        # Basic2에 있고, Basic1에는 없는 열만 골라서 붙인다 (같은 열이 두 번 붙는 것 방지)
        extra = [c for c in extra_wanted if c in b2.columns and c not in df.columns]
        if extra:
            # how="left": Basic1의 선수는 모두 유지하고, Basic2 값이 있으면 붙임
            df = df.merge(b2[["player_id"] + extra], on="player_id", how="left")

    base_cols = ["player_id", "선수명", "팀명", "G", "PA", "AB", "H", "2B", "3B", "HR", "BB", "HBP"]
    require_cols(df, base_cols, label)
    keep = base_cols + [c for c in ["SF", "OPS"] if c in df.columns]
    df = df[keep]
    if "SF" not in df.columns:
        print(f"  [안내] {label}: 희생플라이(SF) 열이 없어 OBP 분모를 PA로 근사합니다.")

    # 열 이름을 영문 소문자로 통일 (str.lower: 'PA' → 'pa', '2B' → '2b')
    df = df.rename(columns={"선수명": "name", "팀명": "team"})
    df.columns = [c.lower() for c in df.columns]

    # 웹에서 읽은 값은 전부 문자열이므로 숫자로 변환 (player_id, name, team 제외)
    for c in df.columns:
        if c not in ("player_id", "name", "team"):
            df[c] = to_num(df[c])

    df["ops_calc"] = calc_ops(df)

    if "ops" in df.columns:
        # 사이트 OPS와 계산 OPS의 차이를 확인 → 0.002 이하면 공식이 맞는 것 (반올림 오차 정도)
        diff = (df["ops"] - df["ops_calc"]).abs().max()
        print(f"  [검증] {label} 사이트 OPS vs 계산 OPS 최대 차이: {diff:.4f}")

        # 월별에서 쓰는 'PA 근사식'의 오차도 시즌 기록으로 미리 확인
        # 기준: 타석 100 이상 선수 (타석이 적은 선수는 1~2개 차이로도 오차가 크게 보이므로 제외)
        approx = calc_ops(df, use_sf=False)
        regular = df["pa"] >= 100
        gap = (df["ops"] - approx)[regular].abs()
        print(f"  [검증] {label} PA 근사식 오차 (100타석 이상): 평균 {gap.mean():.4f}, 최대 {gap.max():.4f}")
    else:
        df["ops"] = df["ops_calc"]  # 월별 기록: 계산값을 OPS로 사용

    df["team"] = team  # 사이트 표기 차이(공백 등)를 없애려고 조회한 팀명으로 통일
    if month is not None:
        df["month"] = month  # 사이트 옵션('3~4월')이 아니라 우리 기준 숫자(4)로 저장
    return df


# =====================================================================
#  5. 메인: 수집 → 저장 → 분석 대상 선정 → 프로젝트 양식 CSV 생성
# =====================================================================
def main():
    driver = make_driver()
    monthly, season = [], []  # 팀·월별 DataFrame을 담아둘 리스트

    # try/finally: 중간에 오류가 나도 브라우저는 반드시 닫히게 한다 (안 닫으면 크롬 프로세스가 계속 남음)
    try:
        for team in TEAMS:
            print(f"[{team}] 시즌 기록 수집")
            season.append(collect(driver, team))          # month=None → 시즌 전체
            for m in MONTHS:
                df = collect(driver, team, m)
                print(f"[{team}] {m}월 → {len(df)}명")
                monthly.append(df)
    finally:
        driver.quit()

    # 리스트에 모인 여러 DataFrame을 하나로 이어 붙인다
    raw = pd.concat(monthly, ignore_index=True)
    season_df = (pd.concat(season, ignore_index=True)
                .rename(columns={"pa": "season_pa", "ops": "season_ops"})
                [["player_id", "name", "team", "season_pa", "season_ops"]])

    # utf-8-sig: 엑셀에서 열어도 한글이 깨지지 않는 인코딩
    raw.to_csv("kbo_monthly_raw.csv", index=False, encoding="utf-8-sig")
    season_df.to_csv("kbo_season.csv", index=False, encoding="utf-8-sig")

    # ── 분석 대상 선정: 구단별 시즌 타석(PA) 상위 N명 ──
    # 타석이 많다 = 시즌 내내 주전으로 뛰었다는 객관적 기준
    picked = (season_df.sort_values("season_pa", ascending=False)  # 타석 많은 순 정렬
                .groupby("team", sort=False)               # 팀별로 묶어서
                .head(PLAYERS_PER_TEAM))                   # 팀마다 위에서 N명

    # ── 선수 x 4~9월 '격자' 만들기 ──
    # how="cross": 모든 조합 생성 (선수 30명 x 6개월 = 180행)
    grid = picked[["player_id", "name", "team"]].merge(pd.DataFrame({"month": MONTHS}), how="cross")

    # 격자에 실제 월별 기록을 붙인다. how="left": 격자 행은 모두 유지
    # 부상·2군으로 기록이 없는 달은 ops가 빈칸(NaN)으로 남는다.
    out = grid.merge(raw[["player_id", "month", "ops", "pa"]], on=["player_id", "month"], how="left")

    # 기록 없는 달의 타석은 0으로 채운다 → 분석 3단계의 'pa < 40 제외'에서 자동으로 걸러짐
    out["pa"] = out["pa"].fillna(0).astype(int)

    out = out.sort_values(["team", "name", "month"]).reset_index(drop=True)
    out.insert(0, "id", range(1, len(out) + 1))  # 맨 앞에 순번(id) 열 추가
    out[["id", "name", "team", "month", "ops", "pa"]].to_csv(
        "kbo_monthly.csv", index=False, encoding="utf-8-sig")

    print(f"\n완료: kbo_monthly.csv {len(out)}행 / 선수 {picked.shape[0]}명")
    print(picked[["team", "name", "season_pa", "season_ops"]].to_string(index=False))


# 이 파일을 직접 실행했을 때만 main()이 돈다.
# (다른 파일에서 import할 때는 실행되지 않음 → 함수만 가져다 쓸 수 있음)
if __name__ == "__main__":
    main()