"""웹버전 서버의 /install: 앱을 처음 받는 사람에게 공유하는 설치 안내 페이지."""

# 새 버전을 릴리즈할 때마다 APK 이름을 BusCalendar.apk로 올리면 이 주소가 늘 최신 버전을 가리킨다.
APK_URL = "https://github.com/kjunbeauty-star/bus-helper/releases/latest/download/BusCalendar.apk"

INSTALL_PAGE = """<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>버스캘린더 설치</title>
<meta property="og:title" content="버스캘린더 설치">
<meta property="og:description" content="버스기사 근무 달력. 설치 방법을 차례대로 안내합니다.">
<link rel="icon" href="/icon-192.png">
<style>
  * { box-sizing: border-box; }
  body { margin: 0; background: #F6F8FA; color: #1F2937; font: 17px/1.6 system-ui, "Noto Sans KR", sans-serif; word-break: keep-all; }
  main { max-width: 480px; margin: 0 auto; padding: 28px 20px 48px; }
  header { text-align: center; margin-bottom: 20px; }
  header img { width: 84px; height: 84px; border-radius: 20px; }
  h1 { font-size: 24px; margin: 12px 0 0; }
  h2 { font-size: 18px; margin: 28px 0 8px; }
  p { margin: 8px 0; }
  .button { display: block; padding: 16px; border-radius: 12px; background: #3F6EA8; color: #fff; text-align: center; text-decoration: none; font-size: 19px; font-weight: 600; }
  .soft { background: #fff; color: #3F6EA8; border: 1px solid #C9D4E2; }
  .small { color: #5B6675; font-size: 15px; text-align: center; }
  .card { background: #fff; border: 1px solid #E3E8EE; border-radius: 12px; padding: 14px 16px; margin: 10px 0; }
  .warn { background: #FBF3E4; border-color: #EBD9B4; }
  ol { margin: 0; padding-left: 24px; }
  li { margin: 10px 0; }
  b { font-weight: 600; }
  [hidden] { display: none; }
</style>
</head>
<body>
<main>
  <header>
    <img src="/icon-192.png" alt="">
    <h1>버스캘린더 설치</h1>
  </header>

  <section id="inapp" hidden>
    <div class="card warn"><b>지금은 카카오톡 안의 창입니다.</b><br>여기서는 앱을 제대로 받지 못할 수 있습니다. 먼저 아래 버튼으로 인터넷 앱에서 열어 주세요.</div>
    <a class="button" id="external" href="#">인터넷 앱에서 열기</a>
    <p class="small">버튼이 안 되면 오른쪽 아래나 위의 메뉴(⋮)에서 <b>다른 브라우저로 열기</b>를 눌러 주세요.</p>
  </section>

  <section id="iphone" hidden>
    <div class="card">아이폰은 설치 파일이 없습니다. 웹버전을 열어 쓰시면 됩니다.</div>
    <a class="button" href="/">웹버전 열기</a>
  </section>

  <section id="android">
    <a class="button" href="__APK_URL__">앱 받기 (안드로이드)</a>
    <p class="small">약 150MB · 와이파이에서 받는 것이 좋습니다</p>
    <div class="card warn"><b>이미 쓰고 계신 분은 앱을 지우지 마세요.</b><br>지우면 넣어 둔 근무가 사라집니다. 그대로 두고 위에 설치하면 근무가 남습니다.</div>

    <h2>설치 순서</h2>
    <div class="card"><ol>
      <li>위의 <b>앱 받기</b>를 누릅니다.</li>
      <li><b>유해한 파일일 수도 있음</b>이라고 나오면 <b>무시하고 다운로드</b>를 누릅니다. 플레이스토어가 아닌 곳에서 받는 앱에는 모두 나오는 안내입니다.</li>
      <li>다 받아지면 <b>열기</b>를 누릅니다.</li>
      <li>설치를 허용하라고 나오면 <b>설정</b>을 눌러 켠 뒤, 뒤로 돌아와 <b>설치</b>(또는 업데이트)를 누릅니다.</li>
    </ol></div>

    <h2>"다운로드 중"에서 멈춘 것 같다면</h2>
    <div class="card">카카오톡에서 열면 숫자가 다 찼는데도 <b>다운로드 중…</b>으로 보일 수 있습니다. <b>취소는 누르지 마세요.</b>
      <ol>
        <li>잠시 기다리면 <b>다운로드 1개 완료</b>로 바뀝니다. <b>열기</b>를 누릅니다.</li>
        <li>그대로면 왼쪽 위 <b>X</b>를 눌러 창을 닫습니다.</li>
        <li><b>무시하고 다운로드</b>가 보이면 누르고, 이어서 <b>열기</b>를 누릅니다.</li>
        <li>아무것도 안 보이면 휴대폰의 <b>내 파일 → 다운로드</b>에서 <b>BusCalendar.apk</b>를 눌러 설치합니다.</li>
      </ol>
    </div>

    <h2>그래도 파일이 없다면</h2>
    <div class="card"><ol>
      <li>이 화면을 다시 열고 오른쪽 위 <b>⋮</b>를 누릅니다.</li>
      <li><b>Chrome 브라우저에서 열기</b>를 누릅니다.</li>
      <li>열린 화면에서 <b>앱 받기</b>를 다시 누릅니다.</li>
    </ol></div>
  </section>
</main>
<script>
  var ua = navigator.userAgent;
  var show = function (id, on) { document.getElementById(id).hidden = !on; };
  if (/iPhone|iPad|iPod/i.test(ua)) {
    show("iphone", true); show("android", false);
  } else if (/KAKAOTALK/i.test(ua)) {
    var link = "kakaotalk://web/openExternal?url=" + encodeURIComponent(location.href);
    document.getElementById("external").href = link;
    show("inapp", true); show("android", false);
    location.href = link;
  }
</script>
</body>
</html>
""".replace("__APK_URL__", APK_URL)
