#!/usr/bin/env python3
"""
erd_gen.py - docs/*.md → DDL + Mermaid ERD 자동 생성 + DBeaver 연동
"""

import os
import sys
import glob
import json
import argparse
import subprocess
import re
from pathlib import Path
from datetime import datetime

try:
    import anthropic
except ImportError:
    print("[ERROR] anthropic 패키지가 필요합니다: pip install anthropic")
    sys.exit(1)


# ──────────────────────────────────────────────
# 1. Markdown 파일 읽기
# ──────────────────────────────────────────────
def read_md_files(docs_dir: str) -> dict[str, str]:
    pattern = os.path.join(docs_dir, "**", "*.md")
    files = glob.glob(pattern, recursive=True)
    if not files:
        print(f"[WARN] {docs_dir} 에서 .md 파일을 찾을 수 없습니다.")
        sys.exit(1)

    contents = {}
    for f in sorted(files):
        rel = os.path.relpath(f, docs_dir)
        contents[rel] = Path(f).read_text(encoding="utf-8")
        print(f"  ✓ 읽기 완료: {rel}")
    return contents


# ──────────────────────────────────────────────
# 2. Claude API 호출
# ──────────────────────────────────────────────
SYSTEM_PROMPT = """당신은 시니어 데이터베이스 아키텍트입니다.
마크다운 문서를 분석하여 다음을 생성합니다:
1. MySQL DDL (CREATE TABLE 문)
2. PostgreSQL DDL (CREATE TABLE 문)
3. Mermaid ERD 코드

응답은 반드시 아래 JSON 형식만 출력하세요 (다른 텍스트 없이):
{
  "mysql_ddl": "-- MySQL DDL\\n...",
  "postgresql_ddl": "-- PostgreSQL DDL\\n...",
  "mermaid_erd": "erDiagram\\n...",
  "tables": ["table1", "table2"],
  "summary": "ERD 요약 설명"
}

규칙:
- 문서에서 엔티티/테이블/속성을 최대한 추론
- 관계(1:N, N:M 등)를 명확히 표현
- PK, FK, NOT NULL, DEFAULT 등 제약조건 포함
- 한국어 컬럼명은 영문 snake_case로 변환
- Mermaid ERD에 관계선 표시 필수
"""

def call_claude_api(md_contents: dict[str, str], api_key: str) -> dict:
    client = anthropic.Anthropic(api_key=api_key)

    # 모든 md 내용을 하나의 메시지로 조합
    combined = "\n\n".join(
        f"=== 파일: {name} ===\n{content}"
        for name, content in md_contents.items()
    )
    user_msg = f"다음 마크다운 문서들을 분석하여 ERD를 생성해주세요:\n\n{combined}"

    print("\n[INFO] Claude API 호출 중...")
    response = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=4096,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_msg}]
    )

    raw = response.content[0].text.strip()
    # JSON 펜스 제거
    raw = re.sub(r"^```json\s*", "", raw)
    raw = re.sub(r"\s*```$", "", raw)

    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        print("[ERROR] Claude 응답 파싱 실패. 원본 응답:")
        print(raw)
        sys.exit(1)


# ──────────────────────────────────────────────
# 3. 파일 저장
# ──────────────────────────────────────────────
def save_outputs(result: dict, output_dir: str, db_type: str):
    os.makedirs(output_dir, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    saved = {}

    if db_type in ("mysql", "both") and result.get("mysql_ddl"):
        path = os.path.join(output_dir, f"schema_mysql_{ts}.sql")
        Path(path).write_text(result["mysql_ddl"], encoding="utf-8")
        saved["mysql"] = path
        print(f"  ✓ MySQL DDL 저장: {path}")

    if db_type in ("postgresql", "both") and result.get("postgresql_ddl"):
        path = os.path.join(output_dir, f"schema_postgresql_{ts}.sql")
        Path(path).write_text(result["postgresql_ddl"], encoding="utf-8")
        saved["postgresql"] = path
        print(f"  ✓ PostgreSQL DDL 저장: {path}")

    if result.get("mermaid_erd"):
        path = os.path.join(output_dir, f"erd_{ts}.mmd")
        Path(path).write_text(result["mermaid_erd"], encoding="utf-8")
        saved["mermaid"] = path
        print(f"  ✓ Mermaid ERD 저장: {path}")

    # 요약 출력
    if result.get("summary"):
        print(f"\n[요약] {result['summary']}")
    if result.get("tables"):
        print(f"[테이블] {', '.join(result['tables'])}")

    return saved


# ──────────────────────────────────────────────
# 4. DBeaver CLI 자동 실행
# ──────────────────────────────────────────────
DBEAVER_PATHS = {
    "win32":  [r"C:\Program Files\DBeaver\dbeaver-ce.exe",
               r"C:\Program Files (x86)\DBeaver\dbeaver-ce.exe"],
    "darwin": ["/Applications/DBeaver.app/Contents/MacOS/dbeaver-ce",
               "/usr/local/bin/dbeaver-ce"],
    "linux":  ["/usr/bin/dbeaver-ce", "/usr/local/bin/dbeaver-ce",
               "/opt/dbeaver/dbeaver-ce"],
}

def find_dbeaver() -> str | None:
    import platform
    sys_key = platform.system().lower()
    if "windows" in sys_key:
        paths = DBEAVER_PATHS["win32"]
    elif "darwin" in sys_key:
        paths = DBEAVER_PATHS["darwin"]
    else:
        paths = DBEAVER_PATHS["linux"]

    for p in paths:
        if os.path.exists(p):
            return p
    # PATH에서 탐색
    result = subprocess.run(["which", "dbeaver-ce"], capture_output=True, text=True)
    if result.returncode == 0:
        return result.stdout.strip()
    return None


def run_dbeaver(dbeaver_path: str, con_str: str, sql_file: str):
    """
    DBeaver CLI로 SQL 실행
    con_str 예시:
      MySQL:      driver=mysql|host=localhost|port=3306|database=mydb|user=root|password=pass
      PostgreSQL: driver=postgresql|host=localhost|port=5432|database=mydb|user=postgres|password=pass
    """
    cmd = [dbeaver_path, "cli", "-con", con_str, "-script", sql_file, "-auto-commit"]
    print(f"\n[DBeaver] 실행 중: {' '.join(cmd)}")

    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if proc.returncode == 0:
        print("  ✓ DBeaver SQL 실행 완료")
        if proc.stdout:
            print(proc.stdout)
    else:
        print(f"  ✗ DBeaver 실행 실패 (exit {proc.returncode})")
        if proc.stderr:
            print(proc.stderr)


# ──────────────────────────────────────────────
# 5. CLI 진입점
# ──────────────────────────────────────────────
def build_parser():
    p = argparse.ArgumentParser(
        description="docs/*.md → DDL + Mermaid ERD 자동 생성",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
사용 예시:
  # 기본 (MySQL + PostgreSQL DDL + Mermaid ERD 생성)
  python erd_gen.py --docs ./docs

  # PostgreSQL만 + DBeaver 자동 실행
  python erd_gen.py --docs ./docs --db postgresql \\
    --dbeaver-con "driver=postgresql|host=localhost|port=5432|database=mydb|user=postgres|password=pass"

  # MySQL + DBeaver 자동 실행
  python erd_gen.py --docs ./docs --db mysql \\
    --dbeaver-con "driver=mysql|host=localhost|port=3306|database=mydb|user=root|password=pass"
        """
    )
    p.add_argument("--docs",        default="./docs",   help="마크다운 파일 디렉토리 (기본: ./docs)")
    p.add_argument("--output",      default="./output", help="출력 디렉토리 (기본: ./output)")
    p.add_argument("--db",          default="both",     choices=["mysql", "postgresql", "both"],
                   help="DDL 대상 DB (기본: both)")
    p.add_argument("--api-key",     default=None,       help="Anthropic API Key (없으면 ANTHROPIC_API_KEY 환경변수 사용)")
    p.add_argument("--dbeaver-con", default=None,       help="DBeaver 연결 문자열 (지정 시 자동 실행)")
    p.add_argument("--dbeaver-path",default=None,       help="DBeaver 실행 파일 경로 (없으면 자동 탐색)")
    return p


def main():
    parser = build_parser()
    args = parser.parse_args()

    # API Key 확인
    api_key = args.api_key or os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("[ERROR] API Key가 필요합니다.\n"
              "  옵션 1: --api-key YOUR_KEY\n"
              "  옵션 2: export ANTHROPIC_API_KEY=YOUR_KEY")
        sys.exit(1)

    print("=" * 50)
    print("  ERD Generator - docs/*.md → DDL + Mermaid")
    print("=" * 50)

    # 1. md 파일 읽기
    print(f"\n[1/4] docs 디렉토리 스캔: {args.docs}")
    md_contents = read_md_files(args.docs)
    print(f"  총 {len(md_contents)}개 파일 로드 완료")

    # 2. Claude API 호출
    print("\n[2/4] Claude API로 ERD 분석 중...")
    result = call_claude_api(md_contents, api_key)
    print("  ✓ ERD 생성 완료")

    # 3. 파일 저장
    print(f"\n[3/4] 결과 저장 중: {args.output}")
    saved = save_outputs(result, args.output, args.db)

    # 4. DBeaver 자동 실행 (선택)
    if args.dbeaver_con:
        print("\n[4/4] DBeaver 자동 실행")
        dbeaver = args.dbeaver_path or find_dbeaver()
        if not dbeaver:
            print("  [WARN] DBeaver 실행 파일을 찾을 수 없습니다.")
            print("  --dbeaver-path 옵션으로 직접 지정하거나 PATH에 dbeaver-ce를 추가하세요.")
        else:
            # con_str에서 driver 추출하여 맞는 SQL 파일 사용
            con_lower = args.dbeaver_con.lower()
            if "postgresql" in con_lower and "postgresql" in saved:
                run_dbeaver(dbeaver, args.dbeaver_con, saved["postgresql"])
            elif "mysql" in con_lower and "mysql" in saved:
                run_dbeaver(dbeaver, args.dbeaver_con, saved["mysql"])
            elif saved:
                # 첫 번째 SQL 파일 사용
                first_sql = next((v for k, v in saved.items() if k != "mermaid"), None)
                if first_sql:
                    run_dbeaver(dbeaver, args.dbeaver_con, first_sql)
    else:
        print("\n[4/4] DBeaver 자동 실행 생략 (--dbeaver-con 미지정)")

    print("\n✅ 완료!")
    print(f"   출력 폴더: {os.path.abspath(args.output)}")
    if "mermaid" in saved:
        print(f"   Mermaid ERD: {saved['mermaid']}")


if __name__ == "__main__":
    main()
