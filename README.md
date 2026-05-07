# ERD Builder MCP

`docs/*.md` 문서를 분석하여 **MySQL/PostgreSQL DDL**과 **Mermaid ERD**를 자동 생성하는 MCP(Model Context Protocol) 서버입니다.  
Claude Code에 등록하면 자연어 한 줄로 ERD 설계부터 DB 적용까지 완료할 수 있습니다.

> **Analyze Markdown docs → Generate DDL + Mermaid ERD → Apply to DB via DBeaver**

---

## 동작 방식 (How it works)

```
docs/*.md  →  [read_docs]  →  Claude 분석  →  [save_outputs]  →  SQL / .mmd 파일
                                                                  ↓
                                                         [apply_to_db]
                                                                  ↓
                                                          DBeaver CLI → DB
```

Claude Code 자체가 ERD를 분석·생성하고, 이 MCP 서버는 **파일 I/O + DBeaver 실행**만 담당합니다.  
(Claude API 이중 호출 없음 → 비용 효율적)

---

## 제공 Tools

| Tool | 역할 |
|------|------|
| `read_docs` | 지정 디렉토리의 `.md` 파일을 모두 읽어 반환 |
| `save_outputs` | MySQL DDL / PostgreSQL DDL / Mermaid ERD 파일 저장 |
| `apply_to_db` | DBeaver CLI로 생성된 SQL을 DB에 직접 적용 |

---

## 요구사항 (Requirements)

- Python 3.11+
- [Claude Code](https://claude.ai/code) (MCP 클라이언트)
- DBeaver CE *(선택, DB 직접 적용 시)*

---

## 설치 (Installation)

```bash
# 1. 저장소 클론
git clone https://github.com/your-username/e2e-erd-builder.git
cd e2e-erd-builder

# 2. 의존성 설치
pip install -r requirements.txt
```

---

## Claude Code에 MCP 등록

### 방법 A — 프로젝트 단위 등록 (권장)

ERD를 생성할 **프로젝트 루트**에 `.claude/settings.json` 파일을 생성하세요.

```json
{
  "mcpServers": {
    "erd-builder": {
      "command": "python",
      "args": ["/절대경로/e2e-erd-builder/mcp_server.py"]
    }
  }
}
```

> Windows 예시:
> ```json
> "args": ["C:\\Users\\yourname\\e2e-erd-builder\\mcp_server.py"]
> ```

### 방법 B — 전역 등록

`~/.claude/settings.json` (Mac/Linux) 또는 `%APPDATA%\Claude\settings.json` (Windows)에 동일하게 추가하면 모든 프로젝트에서 사용 가능합니다.

### 등록 확인

Claude Code를 재시작한 뒤 `/mcp` 명령어로 `erd-builder` 서버가 표시되는지 확인하세요.

---

## 사용법 (Usage)

`docs/` 디렉토리에 마크다운 문서를 작성한 뒤, Claude Code에서 자연어로 요청합니다.

### 1. ERD 생성 + 파일 저장

```
docs/ 폴더의 마크다운을 분석해서 MySQL과 PostgreSQL DDL, Mermaid ERD를 ./output 에 저장해줘
```

### 2. ERD 생성 + DB 직접 적용

```
docs/ 폴더를 분석해서 PostgreSQL DDL을 생성하고,
driver=postgresql|host=localhost|port=5432|database=mydb|user=postgres|password=pass
로 DB에 바로 적용해줘
```

### 3. 특정 디렉토리 지정

```
./project/specs 폴더의 md 파일들로 ERD 만들어줘
```

---

## docs/ 문서 작성 예시

Claude가 ERD를 잘 추론할 수 있도록 엔티티와 관계를 설명하는 마크다운을 작성합니다.

```markdown
# 쇼핑몰 데이터 모델

## 회원 (User)
- 회원 ID, 이메일, 이름, 가입일
- 이메일은 유일값

## 상품 (Product)
- 상품 ID, 이름, 가격, 재고 수량, 카테고리

## 주문 (Order)
- 주문 ID, 주문일시, 상태 (pending/paid/shipped/cancelled)
- 회원 1명은 여러 주문을 할 수 있음 (1:N)

## 주문 상품 (OrderItem)
- 주문과 상품의 중간 테이블 (N:M 관계 해소)
- 수량, 단가 포함
```

---

## 출력 구조 (Output)

```
output/
├── schema_mysql_20250507_120000.sql        ← MySQL DDL
├── schema_postgresql_20250507_120000.sql   ← PostgreSQL DDL
└── erd_20250507_120000.mmd                 ← Mermaid ERD
```

`.mmd` 파일은 [Mermaid Live Editor](https://mermaid.live) 또는 VS Code Mermaid 확장으로 시각화할 수 있습니다.

---

## DBeaver 연결 문자열 형식

| DB | 연결 문자열 |
|----|------------|
| MySQL | `driver=mysql\|host=localhost\|port=3306\|database=mydb\|user=root\|password=pass` |
| PostgreSQL | `driver=postgresql\|host=localhost\|port=5432\|database=mydb\|user=postgres\|password=pass` |

### DBeaver 자동 탐색 경로

| OS | 탐색 경로 |
|----|----------|
| Windows | `C:\Program Files\DBeaver\dbeaver-ce.exe` |
| macOS | `/Applications/DBeaver.app/Contents/MacOS/dbeaver-ce` |
| Linux | `/usr/bin/dbeaver-ce`, `/opt/dbeaver/dbeaver-ce` |

경로가 다르면 `apply_to_db` 호출 시 `dbeaver_path` 인자로 직접 지정하세요.

---

## 기존 CLI 사용법 (Legacy)

MCP 없이 CLI로도 사용 가능합니다.

```bash
export ANTHROPIC_API_KEY="your-api-key"

# 기본 (MySQL + PostgreSQL + Mermaid ERD)
python erd_gen.py --docs ./docs

# PostgreSQL + DBeaver 자동 실행
python erd_gen.py --docs ./docs --db postgresql \
  --dbeaver-con "driver=postgresql|host=localhost|port=5432|database=mydb|user=postgres|password=pass"
```

전체 옵션은 `python erd_gen.py --help` 참고.

---

## License

MIT
