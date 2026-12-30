// "What's new" (corecat 1.7.0's bulb in the sidebar's foot): the newest release's news as pages, a picture and a sentence or two each,
// and the earlier ones a line a feature ("Earlier"). The pictures are of invented papers only (public/news, made by tests/news_pictures.py
// from tests/news_world.py), never of real papers or anyone's library.
import type { News } from '@corecat/ui/components/whats-new'
import { FileSearch, FolderTree, MessageCircle, Rows3, Shapes, Wand2, Waypoints } from 'lucide-react'

export const RELEASES = 'https://github.com/nda111/bibcat/releases'
export const NEWS: News[] = [
  {
    version: '2.4.0', date: '2027-01-01',
    items: [
      { picture: '/news/2.4.0-cat.webp', icon: MessageCircle,
        en: { title: 'askcat can do what you can', text: 'askcat’s cat sits at the bottom right. Click it or press Ctrl+K and ask about what you’ve picked, the collection open, or the whole library: find, check and correct, fill in, merge, tag, file, find PDFs, cite, share. Each change comes as one card, and is one step to undo.' },
        ko: { title: 'askcat이 내가 하는 일을 다 해요', text: '오른쪽 아래의 askcat 고양이를 누르거나 Ctrl+K를 눌러, 고른 문헌이나 열린 컬렉션, 서재 전체에 대해 부탁하세요. 찾기, 서지 확인과 고치기, 정보 채우기, 중복 합치기, 태그, 컬렉션, PDF 찾기, 인용, 공유까지 해요. 바꾸는 것은 카드 하나로 묻고, 되돌리기 한 번으로 돌아가요.' } },
      { picture: '/news/2.4.0-same.webp',
        en: { title: 'Already in your library', text: 'Add a reference you have already, and bibcat shows what differs and asks: merge, overwrite, keep yours, or add it separately. One choice for all, or one each; notes, tags and PDFs stay.' },
        ko: { title: '이미 있는 문헌', text: '이미 있는 문헌을 추가하면 무엇이 다른지 보여 주고 합칠지, 덮어쓸지, 그대로 둘지, 따로 추가할지 물어요. 한 번에 모두 고르거나 하나씩 고를 수 있고, 메모와 태그, PDF는 그대로 남아요.' } },
      { picture: '/news/2.4.0-ask.webp', icon: MessageCircle,
        en: { title: 'Ask about your papers', text: 'Pick some references and ask: askcat reads them and their PDFs, or finds others by topic, and answers in the window. Continue in askcat for a longer talk.' },
        ko: { title: '내 논문에 대해 묻기', text: '문헌을 골라 물어보세요. askcat이 그 문헌과 PDF를 읽거나 주제로 다른 문헌을 찾아 창에서 답해요. 길게 이야기하려면 askcat에서 이어 가요.' } },
      { picture: '/news/2.4.0-organize.webp', icon: FolderTree,
        en: { title: 'Organize in one go', text: 'Ask askcat to organize your library: its plan comes as one card, collections before and after. Untick what you don’t want; what’s done is one step for Undo.' },
        ko: { title: '서재 한 번에 정리', text: 'askcat에게 서재 정리를 부탁하면 정리 계획이 카드 하나로 와요. 컬렉션의 전과 후가 보이고, 원하지 않는 것은 체크를 빼면 돼요. 정리한 것은 실행 취소 한 번으로 되돌려요.' } },
    ],
  },
  {
    version: '2.3.0', date: '2026-12-18',
    items: [
      { picture: '/news/2.3.0-find-pdf.webp', icon: FileSearch,
        en: { title: 'Find PDF', text: 'Press “Find PDF” in a paper’s details, and its free PDF is attached: as it was published if that can be had, or else arXiv’s. One that’s in your files on your server already is linked, not put there twice.' },
        ko: { title: 'PDF 찾기', text: '세부 정보에서 ‘PDF 찾기’를 누르면 무료로 공개된 PDF를 찾아 첨부해요. 게재본을 먼저 찾고, 없으면 arXiv판을 받아요. 서버의 내 파일에 이미 있는 PDF는 새로 만들지 않고 그 파일에 연결해요.' } },
      { picture: '/news/2.3.0-check.webp', icon: Wand2,
        en: { title: 'Corrected all at once', text: 'The reference check now sees a wrong or missing venue too, and finds where a preprint was published. “Correct all as found” puts everything right, and one Undo brings it back.' },
        ko: { title: '한 번에 모두 고치기', text: '참고문헌 검증이 잘못되거나 빠진 게재처도 알아보고, 프리프린트가 실제로 게재된 곳도 찾아요. ‘찾은 정보로 모두 고치기’로 한꺼번에 고치고, 실행 취소 한 번으로 되돌릴 수 있어요.' } },
    ],
  },
  {
    version: '2.2.0', date: '2026-12-17',
    items: [
      { picture: '/news/2.2.0-related.webp', icon: Waypoints,
        en: { title: 'Related works', text: 'Open a paper’s related works from its details: what it builds on and what followed it, most cited or newest first. Press one to go on to its own, and add any of them where you like.' },
        ko: { title: '관련 논문', text: '세부 정보에서 논문의 관련 논문을 열어 보세요. 이 논문이 인용한 논문과 이 논문을 인용한 논문을 인용 많은 순이나 최신순으로 볼 수 있고, 눌러서 그 논문의 관련 논문으로 넘어가거나 원하는 곳에 추가할 수 있어요.' } },
      { picture: '/news/2.2.0-time.webm', icon: Waypoints,
        en: { title: 'By time', text: 'See how they build on each other, the past to the left and what followed to the right. < and > slide through the years, which turn as a dial.' },
        ko: { title: '시간순', text: '논문들이 서로 어떻게 이어지는지 봐요. 왼쪽이 과거, 오른쪽이 이후예요. < 와 > 로 연도를 넘기면 위쪽 연도가 다이얼처럼 돌아가요.' } },
      { picture: '/news/2.2.0-field.webp', icon: Rows3,
        en: { title: 'The field round a paper', text: '“Field” draws the papers two steps out, years across and the field’s strands down, each named and in its own colour. Only the main lines are drawn.' },
        ko: { title: '흐름', text: '‘흐름’은 두 단계 둘레의 논문을 가로로는 연도, 세로로는 분야의 갈래로 그려요. 갈래마다 이름과 색이 있고, 줄기만 선으로 이어요.' } },
      { picture: '/news/2.2.0-pdfcat.webp', icon: Shapes,
        en: { title: 'From pdfcat, and BibTeX', text: 'pdfcat’s “Related works” opens this for the paper you’re reading, without adding it. Cite now has BibTeX beside the styles, and a paper known by its arXiv number is found by it.' },
        ko: { title: 'pdfcat에서, 그리고 BibTeX', text: 'pdfcat의 ‘관련 논문’이 읽고 있는 논문의 관련 논문을 라이브러리에 넣지 않고 바로 열어요. 인용 창에는 BibTeX가 생겼고, arXiv 번호만 있는 논문도 그 번호로 찾아요.' } },
    ],
  },
  { version: '2.1.0', date: '2026-12-17', items: [
    { en: { title: 'PDFs in dbcat', text: 'Attached PDFs are your own files on your server, shown in dbcat; the reference follows them as they move.' }, ko: { title: 'dbcat의 PDF', text: '첨부한 PDF가 서버의 내 파일이 되어 dbcat에 보이고, 옮겨도 참고문헌이 따라가요.' } },
    { en: { title: 'Export to dbcat', text: 'The references picked, in any format, into a folder there.' }, ko: { title: 'dbcat으로 내보내기', text: '고른 참고문헌을 원하는 형식으로 dbcat 폴더에 넣어요.' } },
    { en: { title: 'Faster', text: 'A library of thousands opens and scrolls much faster.' }, ko: { title: '더 빠르게', text: '수천 개의 라이브러리도 훨씬 빨리 열리고 스크롤돼요.' } },
    { en: { title: 'On a phone', text: 'Tap to open, hold to pick, and Back closes what’s open first.' }, ko: { title: '휴대폰에서', text: '탭하면 열리고, 길게 누르면 골라지고, 뒤로 가기는 열린 것부터 닫아요.' } },
  ] },
  { version: '2.0.5', date: '2026-12-14', items: [
    { en: { title: 'Lists on a phone', text: 'A list pulled past its end gives again.' }, ko: { title: '휴대폰의 목록', text: '목록 끝을 넘겨 당겨도 다시 돌아와요.' } },
  ] },
  { version: '2.0.4', date: '2026-12-14', items: [
    { en: { title: 'Newer versions told', text: 'Your server can tell of a newer bibcat.' }, ko: { title: '새 버전 알림', text: '서버가 새 bibcat 버전을 알려 줄 수 있어요.' } },
  ] },
  { version: '2.0.3', date: '2026-12-14', items: [
    { en: { title: 'Cite and Export', text: 'They keep what they show as they close.' }, ko: { title: '인용과 내보내기', text: '닫히는 동안에도 내용이 그대로 보여요.' } },
  ] },
  { version: '2.0.2', date: '2026-12-14', items: [
    { en: { title: 'Shared, in a column', text: 'Shared references are marked in a column of their own, and only while it’s shared.' }, ko: { title: '공유 표시 칸', text: '공유된 참고문헌은 따로 된 칸에 표시되고, 공유 중일 때만 보여요.' } },
  ] },
  { version: '2.0.1', date: '2026-12-14', items: [
    { en: { title: 'PDFs reach your server', text: 'Attached PDFs are sent whenever they can be, and the others in a shared collection can open them.' }, ko: { title: 'PDF가 서버로', text: '첨부한 PDF가 보낼 수 있을 때마다 서버로 가고, 공유 컬렉션의 다른 사람도 열 수 있어요.' } },
  ] },
  { version: '2.0.0', date: '2026-12-13', items: [
    { en: { title: 'One account', text: 'One account for the CSW Studio apps, on your own server: your library in all your browsers.' }, ko: { title: '하나의 계정', text: 'CSW Studio 앱들이 내 서버의 계정 하나를 함께 써요. 라이브러리가 모든 브라우저에서 같아요.' } },
    { en: { title: 'Shared collections', text: 'Share a collection with other accounts, as a viewer, an editor or a manager.' }, ko: { title: '컬렉션 공유', text: '컬렉션을 다른 계정과 보기, 편집, 관리 권한으로 공유해요.' } },
    { en: { title: 'Send to an account', text: 'Send references with a note; they arrive in the other’s Mailbox.' }, ko: { title: '다른 계정에 보내기', text: '참고문헌을 메모와 함께 보내면 상대의 우편함에 도착해요.' } },
    { en: { title: 'pdfcat and bibcat together', text: 'Add from pdfcat, and open in pdfcat, without the extensions.' }, ko: { title: 'pdfcat과 함께', text: '확장 프로그램 없이 pdfcat에서 추가하고 pdfcat으로 열어요.' } },
    { en: { title: 'Tidy up', text: 'Finds references there twice.' }, ko: { title: '서지 정리', text: '두 번 들어간 참고문헌을 찾아 줘요.' } },
  ] },
]
