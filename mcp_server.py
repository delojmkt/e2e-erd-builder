#!/usr/bin/env python3
"""
mcp_server.py - ERD Builder MCP Server

docs/*.md 읽기, DDL/ERD 저장, DBeaver CLI 실행을 MCP tool로 노출합니다.
ERD 분석(AI)은 Claude Code가 직접 수행하고, 이 서버는 파일 I/O + DB 실행만 담당합니다.
"""

import os
import glob
import subprocess
import platform
from pathlib import Path
from datetime import datetime

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("erd-builder")


# ──────────────────────────────────────────────
# Tool 1: docs 디렉토리의 마크다운 파일 읽기
# ──────────────────────────────────────────────
@mcp.tool()
def read_docs(docs_dir: str = "./docs") -> str:
    """
    지정한 디렉토리에서 모든 .md 파일을 읽어 하나의 텍스트로 반환합니다.
    Claude가 이 내용을 분석하여 ERD를 생성합니다.

    Args:
        docs_dir: 마크다운 파일이 있는 디렉토리 경로 (기본: ./docs)

    Returns:
        모든 md 파일의 내용 (파일명 구분자 포함)
    """
    pattern = os.path.join(docs_dir, "**", "*.md")
    files = sorted(glob.glob(pattern, recursive=True))

    if not files:
        return f"[ERROR] {docs_dir} 에서 .md 파일을 찾을 수 없습니다."

    parts = []
    for f in files:
        rel = os.path.relpath(f, docs_dir)
        content = Path(f).read_text(encoding="utf-8")
        parts.append(f"=== 파일: {rel} ===\n{content}")

    return f"[총 {len(files)}개 파일 로드]\n\n" + "\n\n".join(parts)


# ──────────────────────────────────────────────
# Tool 2: DDL + Mermaid ERD 파일 저장
# ──────────────────────────────────────────────
@mcp.tool()
def save_outputs(
    output_dir: str = "./output",
    mysql_ddl: str = "",
    postgresql_ddl: str = "",
    mermaid_erd: str = "",
) -> dict:
    """
    Claude가 생성한 DDL과 Mermaid ERD를 파일로 저장합니다.

    Args:
        output_dir:     저장 디렉토리 (기본: ./output)
        mysql_ddl:      MySQL DDL 내용 (빈 문자열이면 저장 안 함)
        postgresql_ddl: PostgreSQL DDL 내용 (빈 문자열이면 저장 안 함)
        mermaid_erd:    Mermaid ERD 내용 (빈 문자열이면 저장 안 함)

    Returns:
        저장된 파일 경로 dict {"mysql": "...", "postgresql": "...", "mermaid": "..."}
    """
    os.makedirs(output_dir, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    saved = {}

    if mysql_ddl.strip():
        path = os.path.join(output_dir, f"schema_mysql_{ts}.sql")
        Path(path).write_text(mysql_ddl, encoding="utf-8")
        saved["mysql"] = os.path.abspath(path)

    if postgresql_ddl.strip():
        path = os.path.join(output_dir, f"schema_postgresql_{ts}.sql")
        Path(path).write_text(postgresql_ddl, encoding="utf-8")
        saved["postgresql"] = os.path.abspath(path)

    if mermaid_erd.strip():
        path = os.path.join(output_dir, f"erd_{ts}.mmd")
        Path(path).write_text(mermaid_erd, encoding="utf-8")
        saved["mermaid"] = os.path.abspath(path)

    if not saved:
        return {"error": "저장할 내용이 없습니다. mysql_ddl, postgresql_ddl, mermaid_erd 중 하나 이상을 입력하세요."}

    return {"saved": saved, "output_dir": os.path.abspath(output_dir)}


# ──────────────────────────────────────────────
# Tool 3: DBeaver CLI로 DB에 SQL 적용
# ──────────────────────────────────────────────
DBEAVER_PATHS = {
    "windows": [
        r"C:\Program Files\DBeaver\dbeaver-ce.exe",
        r"C:\Program Files (x86)\DBeaver\dbeaver-ce.exe",
    ],
    "darwin": [
        "/Applications/DBeaver.app/Contents/MacOS/dbeaver-ce",
        "/usr/local/bin/dbeaver-ce",
    ],
    "linux": [
        "/usr/bin/dbeaver-ce",
        "/usr/local/bin/dbeaver-ce",
        "/opt/dbeaver/dbeaver-ce",
    ],
}


def _find_dbeaver() -> str | None:
    sys_key = platform.system().lower()
    paths = DBEAVER_PATHS.get(sys_key, DBEAVER_PATHS["linux"])
    for p in paths:
        if os.path.exists(p):
            return p
    result = subprocess.run(["which", "dbeaver-ce"], capture_output=True, text=True)
    if result.returncode == 0:
        return result.stdout.strip()
    return None


@mcp.tool()
def apply_to_db(
    sql_file: str,
    dbeaver_con: str,
    dbeaver_path: str = "",
) -> str:
    """
    DBeaver CLI를 사용하여 SQL 파일을 DB에 적용합니다.

    Args:
        sql_file:     실행할 SQL 파일 경로 (save_outputs 결과의 mysql 또는 postgresql 경로)
        dbeaver_con:  DBeaver 연결 문자열
                      MySQL:      "driver=mysql|host=localhost|port=3306|database=mydb|user=root|password=pass"
                      PostgreSQL: "driver=postgresql|host=localhost|port=5432|database=mydb|user=postgres|password=pass"
        dbeaver_path: DBeaver 실행 파일 경로 (빈 문자열이면 자동 탐색)

    Returns:
        실행 결과 메시지
    """
    if not os.path.exists(sql_file):
        return f"[ERROR] SQL 파일을 찾을 수 없습니다: {sql_file}"

    dbeaver = dbeaver_path.strip() or _find_dbeaver()
    if not dbeaver:
        return (
            "[ERROR] DBeaver 실행 파일을 찾을 수 없습니다.\n"
            "dbeaver_path 인자로 직접 경로를 지정하거나 PATH에 dbeaver-ce를 추가하세요."
        )

    cmd = [dbeaver, "cli", "-con", dbeaver_con, "-script", sql_file, "-auto-commit"]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if proc.returncode == 0:
            return f"[SUCCESS] DBeaver SQL 실행 완료\n{proc.stdout}".strip()
        else:
            return f"[ERROR] DBeaver 실행 실패 (exit {proc.returncode})\n{proc.stderr}".strip()
    except subprocess.TimeoutExpired:
        return "[ERROR] DBeaver 실행 시간 초과 (60초)"
    except Exception as e:
        return f"[ERROR] DBeaver 실행 중 예외 발생: {e}"


if __name__ == "__main__":
    mcp.run()
