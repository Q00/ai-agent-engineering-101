export type ForumRequest = {
    ts: number;
    text: string;
}

export type ForumResumeProps = {
    me: string;
    request: ForumRequest;
    reply: { ts: number };
    send: (text:string, publish: boolean, requestId: string) => void | Promise<void>;
}

export type Continuation = {
    source: string;
    id: string;
}


