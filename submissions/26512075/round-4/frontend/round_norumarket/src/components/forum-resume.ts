import type { Continuation, ForumRequest, ForumResumeProps } from "../types/types";




const STORAGE_KEY = 'forum-continuation';
let continuation: Continuation | null = null;

function createNewSession() {
    const sessionId:string = '';

    return sessionId;
}

function continuationId(
    me: string,
    request: ForumRequest,
    reply: ForumResumeProps['reply']
): string {
    const source = JSON.stringify([me, request.ts, request.text, reply.ts]);

    if (!continuation) {
        try {
            continuation = JSON.parse(
                sessionStorage.getItem(STORAGE_KEY) ?? 'null',
            ) as Continuation | null;
        } catch(e) {
            console.error(e);
        }
    } else {
        createNewSession();
    }

    if (continuation?.source !== source || typeof continuation?.id !== 'string') {
        const byte = crypto.getRandomValues(new Uint8Array(16));
        const id = Array.from(byte, b => b.toString(16).padStart(2, '0')).join('');
        continuation = {source, id};

        try {
            sessionStorage.setItem(STORAGE_KEY, JSON.stringify(continuation));
        } catch {
            //session checking > continuationID = sessionStorage.getItem()
        }
    }

    return continuation.id;
}

export function createForumResumeCard({
    me, request, reply, send
}: ForumResumeProps): HTMLDivElement {
    const card = document.createElement('div');
    card.className = 'card';

    const quote = document.createElement('div');
    quote.textContent = `request: ${request.text}`;

    const btn = document.createElement('button');
    btn.id = 'resume-forum';
    btn.className = 'btn-forum';
    btn.type = 'button';
    btn.textContent = '이 내용으로 포럼 게시 요청';

    btn.addEventListener('click', () => {
        const reqId = continuationId(me, request, reply);
        btn.disabled = true;
        void send(request.text, true, reqId);
    });

    card.append(quote, btn);
    return card;
}






