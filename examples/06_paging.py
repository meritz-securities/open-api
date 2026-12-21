"""연속 조회 — 마지막 페이지까지 이어 받는다.

  python examples/06_paging.py

계좌 계열은 rsp_cd 가 "5762" 면 다음 페이지가 있다는 뜻이다. **오류가 아니다.**
시세 계열(일봉·분봉·체결추이·순위 등)은 성공 코드가 "0000" 그대로이고 응답의 tr_cont 가 "1" 이면
다음 페이지가 있다.

순회는 paginate() 가 한다. 직접 돌리면 세 가지를 틀리기 쉽다.
  · 연속조회 키의 오른쪽 공백을 잘라내면 다른 구간이 오거나 조용히 0건이 온다
  · 서버가 키를 바꾸지 않으면 같은 구간이 영원히 돌아온다
  · 다음 페이지 신호가 계열마다 다르다. paginate() 는 계좌 계열 6건과 시세 계열 30건을
    지원하며 신호를 알아서 구분한다 — docs/faq.md 6장 참고

일봉처럼 시세 계열을 끝까지 받으려면 api 만 바꾸면 된다.
  paginate(c, cat.get("market_candles_days"), {...}, max_pages=5)
"""
import datetime

from meritz import MeritzError, client, load_catalog, paginate

cat, c = load_catalog(), client()
api = cat.get("transactions")

today = datetime.date.today()
params = {"from": (today - datetime.timedelta(days=30)).strftime("%Y%m%d"),
          "to": today.strftime("%Y%m%d")}

try:
    res = paginate(c, api, params)
except MeritzError as e:
    raise SystemExit(f"호출 실패: {e}") from None

print(f"{res['pages']}페이지 · {len(res['rows'])}건")

# truncated 는 **끝까지 받지 못했다**는 뜻이다. 건수를 합계로 쓰기 전에 봐야 한다.
if res["truncated"]:
    print(f"※ {res['note']}")
