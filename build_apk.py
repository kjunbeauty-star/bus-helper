"""APK 빌드 + 결과 검사.

회사용:  python build_apk.py             → build/apk
범용:    python build_apk.py --general   → build/apk_general  (회사 노선·시간표가 없는 별도 앱)
검사만:  python build_apk.py [--general] --check 파일.apk

`flet build apk`를 직접 실행하면 앱 포장이 중간에 실패해도 "성공"으로 끝날 수 있다.
(포장 도구가 cp949로 출력된 한글 파일명을 읽다가 멈추지만 종료 코드는 0. History.md 참고)
그래서 항상 UTF-8로 실행하고, 완성된 APK 안을 직접 확인한다.
"""
import ast
import io
import msvcrt
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tomllib
import zipfile

ROOT = Path(__file__).resolve().parent
APK_DIR = ROOT / "build" / "apk"
# flet은 결과 폴더를 통째로 지웠다 만든다. build/apk가 탐색기에 열려 있으면 실패하므로 따로 받는다.
STAGING_DIR = ROOT / "build" / "apk_new"
LOCK_FILE = "flutter_pubspec.lock"

# 범용 버전은 소스를 이 폴더에 복사하고 회사 자료를 비운 뒤 빌드한다. 경로가 길면 안드로이드 빌드가
# 실패할 수 있어 폴더 이름을 짧게 둔다. 이 폴더의 파일은 빌드할 때마다 새로 만들므로 고치지 않는다.
GENERAL_DIR = ROOT / "build" / "g"
GENERAL_APK_DIR = ROOT / "build" / "apk_general"
GENERAL_SCHEDULE = {
    "APP_NAME": "버스캘린더 공용",
    "APP_NOTICE": "※ 본 앱은 현직 버스기사가 만든 캘린더형 근무관리 앱입니다.",
    "DEPOT_ROUTES": {},
    "ROUTE_SCHEDULES": {},
    "ROUTE_TRIPS": {},
}
# name이 다르면 안드로이드가 다른 앱으로 보아 회사용과 함께 설치할 수 있다.
GENERAL_PYPROJECT = (
    ('product = "버스캘린더"', 'product = "버스캘린더 공용"'),
    ('artifact = "BusCalendar_MJSE_V2"', 'artifact = "BusCalendar_General_V2"'),
    ('name = "busdrivehelper"', 'name = "buscalendar_general"'),
)
COMPANY_WORDS = ("미추홀", "제물포")


def load_config(project=ROOT):
    with (project / "pyproject.toml").open("rb") as stream:
        return tomllib.load(stream)


def general_schedule(source):
    """route_schedule.py에서 회사 자료만 비운 소스를 돌려준다."""
    lines = source.splitlines(keepends=True)
    found = set()
    for node in reversed(ast.parse(source).body):
        name = node.targets[0].id if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name) else ""
        if name in GENERAL_SCHEDULE:
            lines[node.lineno - 1:node.end_lineno] = [f"{name} = {GENERAL_SCHEDULE[name]!r}\n"]
            found.add(name)
    if found != GENERAL_SCHEDULE.keys():
        raise ValueError(f"route_schedule.py에서 찾지 못했습니다: {GENERAL_SCHEDULE.keys() - found}")
    return "".join(lines)


def prepare_general(target=GENERAL_DIR):
    """APK에 들어갈 파일만 target에 새로 복사하고 범용으로 바꾼다. 빌드 중간 파일(build)은 남긴다."""
    target.mkdir(parents=True, exist_ok=True)
    for old in target.iterdir():
        if old.name != "build":
            shutil.rmtree(old) if old.is_dir() else old.unlink()
    exclude = set(load_config()["tool"]["flet"]["app"]["exclude"]) | {"build"}
    for item in ROOT.iterdir():
        if item.is_dir() and (item.name == "extensions" or item.name not in exclude):
            shutil.copytree(item, target / item.name, ignore=shutil.ignore_patterns("build", "__pycache__", "*.egg-info"))
        elif item.is_file() and item.name not in exclude:
            shutil.copy2(item, target / item.name)
    schedule = target / "route_schedule.py"
    schedule.write_text(general_schedule(schedule.read_text(encoding="utf-8")), encoding="utf-8")
    config = target / "pyproject.toml"
    text = config.read_text(encoding="utf-8")
    for old, new in GENERAL_PYPROJECT:
        if text.count(old) != 1:
            raise ValueError(f"pyproject.toml에서 찾지 못했습니다: {old}")
        text = text.replace(old, new)
    # 제외 목록에 적힌 회사 시간표 파일 이름도 앱에 들어가지 않게 뺀다.
    text = "".join(line for line in text.splitlines(keepends=True) if not any(word in line for word in COMPANY_WORDS))
    config.write_text(text, encoding="utf-8")
    return target


def check_apk(apk_path, project=ROOT):
    """문제 목록을 돌려준다. 비어 있으면 정상."""
    config = load_config(project)
    exclude = set(config["tool"]["flet"]["app"]["exclude"])
    problems = []
    with zipfile.ZipFile(apk_path) as apk:
        names = apk.namelist()
        with zipfile.ZipFile(io.BytesIO(apk.read("assets/app.zip"))) as app:
            app_names = {name.replace("\\", "/") for name in app.namelist()}
            if "pyproject.toml" not in app_names:
                problems.append("앱 묶음에 pyproject.toml이 없습니다.")
            else:
                packed = tomllib.loads(app.read("pyproject.toml").decode("utf-8"))["project"]["version"]
                if packed != config["project"]["version"]:
                    problems.append(f"옛 앱이 들어갔습니다: 버전 {packed} (현재 {config['project']['version']})")
            for source in sorted(project.glob("*.py")):
                if source.name in exclude:
                    continue
                compiled = source.stem + ".pyc"
                if compiled not in app_names:
                    problems.append(f"컴파일된 파일이 없습니다: {compiled}")
                # .pyc 앞부분의 12~16바이트는 원본 파일 크기다.
                elif struct.unpack("<I", app.read(compiled)[12:16])[0] != source.stat().st_size & 0xFFFFFFFF:
                    problems.append(f"현재 소스와 다른 파일입니다: {compiled}")
            if project != ROOT:
                for name in sorted(app_names):
                    if not name.endswith("/") and any(word.encode() in app.read(name) for word in COMPANY_WORDS):
                        problems.append(f"범용 앱에 회사 자료가 들어 있습니다: {name}")
            packed_top = {name.split("/")[0] for name in app_names}
            hidden = {Path(name).stem + ".pyc" if name.endswith(".py") else name for name in exclude}
            for name in sorted(packed_top & (exclude | hidden)):
                problems.append(f"넣지 말아야 할 항목이 있습니다: {name}")
        with zipfile.ZipFile(io.BytesIO(apk.read("assets/sitepackages.zip"))) as packages:
            package_names = packages.namelist()
            for name in ("work_alarm/service.pyc", "flet/__init__.pyc"):
                if name not in package_names:
                    problems.append(f"파이썬 모듈이 없습니다: {name}")
        if not any(b"com/buscalendar/work_alarm/WorkAlarmPlugin" in apk.read(name)
                   for name in names if name.startswith("classes") and name.endswith(".dex")):
            problems.append("안드로이드 알람 모듈(work_alarm)이 빠졌습니다. 알람이 울리지 않습니다.")
        libraries = [name for name in names if name.endswith("/libapp.so")]
        if not libraries or any(b"WorkAlarmService" not in apk.read(name) for name in libraries):
            problems.append("화면 쪽 알람 연결(WorkAlarmService)이 빠졌습니다. 시작할 때 10초 멈춥니다.")
        if any(b"FixedTextScale" not in apk.read(name) for name in libraries):
            problems.append("글자 크기 고정(FixedTextScale)이 빠졌습니다. 달력이 나오지 않습니다.")
    return problems


def acquire_lock():
    """동시에 두 번 빌드하면 결과가 섞이므로 하나만 허용한다. 프로그램이 끝나면 자동으로 풀린다."""
    (ROOT / "build").mkdir(exist_ok=True)
    lock = open(ROOT / "build" / ".build_apk.lock", "w")
    try:
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        lock.close()
        return None
    return lock


def clear_moved_cache(build_dir, location):
    """프로젝트 폴더를 옮겼다면 자동 생성된 중간 파일을 비운다. 비웠으면 True.

    중간 파일에는 옛 폴더 주소가 적혀 있어, 그대로 쓰면 지운 옛 폴더가 다시 생긴다.
    이전 APK와 진단 기록(previous_apk, diagnostics)은 건드리지 않는다.
    """
    marker = build_dir / ".project_path"
    if marker.exists() and marker.read_text(encoding="utf-8") == str(location):
        return False
    for name in ("flutter", "flutter-packages", "flutter-packages-temp", "site-packages", "python-app", ".hash"):
        if (build_dir / name).exists():
            shutil.rmtree(build_dir / name)
    marker.write_text(str(location), encoding="utf-8")
    return True


def add_build_number(apk_path):
    """파일 이름에 빌드 번호를 붙인다. 이름이 같으면 폰에서 옛 파일을 설치하기 쉽다."""
    number = load_config()["tool"]["flet"]["build_number"]
    return apk_path.replace(apk_path.with_name(f"{apk_path.stem}_b{number}.apk"))


def publish(apk_path, apk_dir, previous):
    """완성된 APK를 apk_dir에 넣고 그 안의 옛 APK는 previous로 옮긴다."""
    apk_dir.mkdir(parents=True, exist_ok=True)
    for old in apk_dir.glob("*.apk"):
        previous.mkdir(parents=True, exist_ok=True)
        try:
            kept = previous / f"{old.stem}_{int(old.stat().st_mtime)}.apk"
            if not kept.exists():
                shutil.copy2(old, kept)
            old.unlink()
        except OSError:
            # 폰으로 복사 중인 파일은 그대로 둔다. 이름의 빌드 번호로 구분할 수 있다.
            print(f"사용 중이라 옮기지 못한 옛 APK: {old.name}")
    return Path(shutil.move(apk_path, apk_dir / apk_path.name))


def report(apk_path, project=ROOT):
    problems = check_apk(apk_path, project)
    print(f"\n검사: {apk_path} ({apk_path.stat().st_size / 1e6:.0f}MB)")
    if problems:
        print("[실패] 이 APK는 설치하거나 배포하지 마세요.")
        for problem in problems:
            print(" -", problem)
        return 1
    print("[정상] 버전, 소스, 알람 모듈을 모두 확인했습니다.")
    return 0


def main():
    options = sys.argv[1:]
    general = "--general" in options
    if general:
        options.remove("--general")
    if len(options) == 2 and options[0] == "--check":
        return report(Path(options[1]), GENERAL_DIR if general else ROOT)

    lock = acquire_lock()
    if lock is None:
        print("이미 다른 빌드가 진행 중입니다. 끝난 뒤에 다시 실행하세요.")
        return 1

    project = prepare_general() if general else ROOT
    build_dir = project / "build"
    build_dir.mkdir(exist_ok=True)
    try:
        if clear_moved_cache(build_dir, project):
            print("폴더 위치가 바뀌어 중간 파일을 새로 만듭니다. 이번 빌드는 평소보다 오래 걸립니다.")
    except OSError as error:
        print(f"[실패] 옛 중간 파일을 지우지 못했습니다. 이전 빌드의 Gradle이 파일을 쓰고 있을 수 있습니다. 컴퓨터를 다시 켠 뒤 실행하세요.\n{error}")
        return 1

    # 화면 부품(Flutter 패키지) 버전을 검증된 목록으로 고정한다. 없으면 빌드할 때마다
    # 최신 버전을 받아 서로 맞지 않는 조합이 될 수 있다.
    (build_dir / "flutter").mkdir(exist_ok=True)
    shutil.copyfile(ROOT / LOCK_FILE, build_dir / "flutter" / "pubspec.lock")

    # 이전 포장 결과가 남아 있으면 실패했을 때 옛 앱이 그대로 들어간다.
    shutil.rmtree(build_dir / "python-app", ignore_errors=True)
    (build_dir / ".hash" / "package").unlink(missing_ok=True)

    local_python = ROOT / "build_env" / "Scripts" / "python.exe"
    python = local_python if local_python.exists() else Path(sys.executable)
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    # AppData의 임시 폴더에서는 Java가 "Unable to establish loopback connection"으로
    # 실패할 수 있어, 내부 연결에 쓰는 폴더만 프로젝트 안으로 바꾼다.
    socket_dir = ROOT / "build" / "t"
    socket_dir.mkdir(parents=True, exist_ok=True)
    env["JAVA_TOOL_OPTIONS"] = f'{env.get("JAVA_TOOL_OPTIONS", "")} "-Djdk.net.unixdomain.tmpdir={socket_dir}"'.strip()
    result = subprocess.run([str(python), "-m", "flet_cli.cli", "build", "apk", "--yes", "--output", str(STAGING_DIR), *options], cwd=project, env=env)
    if result.returncode:
        print("\n[실패] 빌드가 완료되지 않았습니다.")
        return result.returncode
    built = sorted(STAGING_DIR.glob("*.apk"))
    if not built:
        print("\n[실패] APK 파일이 만들어지지 않았습니다.")
        return 1
    previous = ROOT / "build" / "previous_apk"
    apk_dir = GENERAL_APK_DIR if general else APK_DIR
    return max(report(publish(add_build_number(path), apk_dir, previous), project) for path in built)


if __name__ == "__main__":
    sys.exit(main())
