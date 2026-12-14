import './globals.css';
import type {Metadata, Viewport} from 'next';

export const metadata: Metadata = {title: 'Hermes Shop 분석', robots: {index: false}};
export const viewport: Viewport = {width: 'device-width', initialScale: 1, themeColor: [{media: '(prefers-color-scheme: light)', color: '#FAFAFA'}, {media: '(prefers-color-scheme: dark)', color: '#09090B'}]};

export default function RootLayout({children}: {children: React.ReactNode}) {
  return <html lang="ko">
    <head>
      <link rel="icon" href="/icon.svg" />
      {/* the kit's SDK: miniapp.chat() sends the review request to the agent, as the chat page does */}
      <script src="/miniapp.js" defer />
    </head>
    <body>{children}</body>
  </html>;
}
