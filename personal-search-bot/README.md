# Personal Knowledge Search Bot

삼성 갤럭시 노트, 로컬 파일, OneDrive를 자연어로 검색하는 로컬 RAG 챗봇입니다.

## 특징

- **삼성노트** `.snote` 파일 파싱 (텍스트 + 손글씨 OCR)
- **로컬 파일** 자동 인덱싱 및 실시간 변경 감지 (watchdog)
- **OneDrive** Microsoft Graph API 델타 동기화 (15분 간격)
- **한국어 임베딩** `paraphrase-multilingual-MiniLM-L12-v2`
- **ChromaDB** 로컬 벡터 DB (외부 서버 불필요)
- **Claude API** RAG 기반 답변 + 출처 인용
- **React UI** 소스 필터, 스트리밍 답변, 다크모드

## 프로젝트 구조

```
personal-search-bot/
├── backend/
│   ├── main.py                  # FastAPI 진입점
│   ├── config.py                # 환경변수 설정
│   ├── indexer/
│   │   ├── chunker.py           # 텍스트 청크 분할
│   │   ├── local_indexer.py     # 로컬 파일 인덱서 + watchdog
│   │   ├── samsung_notes.py     # .snote 파싱 + OCR
│   │   └── onedrive_indexer.py  # Microsoft Graph API 연동
│   ├── search/
│   │   ├── embedder.py          # sentence-transformers 래퍼
│   │   ├── vector_store.py      # ChromaDB CRUD
│   │   └── retriever.py         # 멀티소스 검색 + 랭킹
│   └── chat/
│       ├── claude_client.py     # Anthropic API 클라이언트
│       └── rag_chain.py         # RAG 파이프라인
├── frontend/
│   └── src/
│       ├── App.jsx
│       ├── components/
│       │   ├── ChatWindow.jsx
│       │   ├── MessageBubble.jsx
│       │   ├── SourceCard.jsx
│       │   └── SourceFilter.jsx
│       └── api/client.js
├── .env.example
└── requirements.txt
```

## 빠른 시작

### 1. 환경 설정

```bash
cp .env.example .env
# .env 파일을 편집하여 API 키 입력
```

### 2. Python 백엔드

```bash
# 가상환경 생성
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate

# 패키지 설치
pip install -r requirements.txt

# 서버 실행 (프로젝트 루트에서)
uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
```

### 3. React 프론트엔드

```bash
cd frontend
npm install
npm run dev
# http://localhost:5173 에서 접속
```

## 환경변수 설명

| 변수 | 설명 |
|------|------|
| `ANTHROPIC_API_KEY` | Anthropic Claude API 키 |
| `MICROSOFT_CLIENT_ID` | Azure AD 앱 등록 클라이언트 ID |
| `MICROSOFT_CLIENT_SECRET` | Azure AD 클라이언트 시크릿 |
| `ONEDRIVE_REFRESH_TOKEN` | OneDrive OAuth2 Refresh Token |
| `OCR_PROVIDER` | `azure` 또는 `google` |
| `AZURE_VISION_KEY` | Azure Computer Vision API 키 |
| `AZURE_VISION_ENDPOINT` | Azure Computer Vision 엔드포인트 |
| `LOCAL_WATCH_PATHS` | 감시할 로컬 경로 (쉼표 구분) |
| `SAMSUNG_NOTES_BACKUP_PATH` | 삼성노트 .snote 백업 폴더 경로 |
| `CHROMA_DB_PATH` | ChromaDB 저장 경로 (기본: `./data/chromadb`) |

## API 엔드포인트

| Method | Path | 설명 |
|--------|------|------|
| `GET` | `/health` | 헬스 체크 |
| `GET` | `/api/status` | 인덱싱 통계 (컬렉션별 청크 수) |
| `POST` | `/api/chat` | 채팅 (단일 응답) |
| `POST` | `/api/chat/stream` | 채팅 (SSE 스트리밍) |
| `POST` | `/api/index` | 수동 재인덱싱 트리거 |

### `/api/chat` 요청 예시

```json
{
  "query": "지난 달 회의 내용 요약해줘",
  "history": [],
  "source_filter": ["local", "onedrive"],
  "top_k": 10
}
```

## OneDrive 인증 설정

1. [Azure Portal](https://portal.azure.com) → 앱 등록 → 새 등록
2. 지원되는 계정 유형: "개인 Microsoft 계정 포함"
3. 리다이렉트 URI: `http://localhost` (공용 클라이언트)
4. API 권한: `Files.Read`, `offline_access`
5. 아래 스크립트로 refresh token 획득:

```python
import msal, json

app = msal.PublicClientApplication(
    "YOUR_CLIENT_ID",
    authority="https://login.microsoftonline.com/common"
)
flow = app.initiate_device_flow(scopes=["Files.Read", "offline_access"])
print(flow["message"])  # 브라우저에서 코드 입력
result = app.acquire_token_by_device_flow(flow)
print("Refresh token:", result.get("refresh_token"))
```

## 삼성노트 동기화 방법

갤럭시 태블릿 설정:
1. 삼성노트 앱 → 설정 → 백업 및 복원
2. OneDrive 또는 로컬 공유 폴더로 자동 백업 설정
3. `.env`의 `SAMSUNG_NOTES_BACKUP_PATH`를 해당 경로로 지정

## 지원 파일 형식

| 형식 | 처리 방식 |
|------|----------|
| `.txt`, `.md` | 직접 읽기 |
| `.pdf` | pdfplumber 텍스트 추출 |
| `.docx` | python-docx |
| `.xlsx` | openpyxl |
| `.pptx` | python-pptx |
| `.jpg`, `.png` | Azure/Google Vision OCR |
| `.snote` | ZIP 파싱 → XML 텍스트 + 이미지 OCR |

## 주의사항

- 모든 데이터는 로컬 ChromaDB에만 저장됩니다.
- Claude API 호출 시에만 외부 네트워크를 사용합니다.
- OneDrive 파일은 텍스트 추출 후 즉시 메모리에서 폐기합니다.
- `.env` 파일은 절대 커밋하지 마세요.
