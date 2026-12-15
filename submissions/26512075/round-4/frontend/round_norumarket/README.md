# Round 4 미니앱 브라우저 테스트

Node.js 24와 npm을 사용하는 Linux 또는 WSL 환경에서 이 디렉터리로 이동해 실행합니다.

```sh
npm ci
npm run test:install
npm test
```

- `npm run test:install`은 Playwright의 Chromium을 프로젝트의 `node_modules`에 설치합니다. `npm ci`로 이 디렉터리를 다시 만들었다면 브라우저도 다시 설치합니다.
- `npm test`는 Vite로 `node_modules/.tmp/miniapp-test`에 빌드하고 `127.0.0.1:4175`에서 임시 서버를 실행합니다. 운영용 `../../app`은 그대로 유지됩니다.
- `npm test -- -g "포럼"`으로 제목에 포럼이 포함된 테스트만 실행할 수 있습니다.
- `tests/miniapp.spec.js`는 채팅, 게시 권한 및 중복 방지, 도구 승인, 가격 정책 등록, 내비게이션, 터치 입력을 검증합니다. 상점 SDK인 `/miniapp.js`는 `tests/miniapp.mock.js`로 대체하므로 API 키나 백엔드가 필요하지 않고 실제 게시나 결제도 일어나지 않습니다.

# React + TypeScript + Vite

This template provides a minimal setup to get React working in Vite with HMR and some ESLint rules.

Currently, two official plugins are available:

- [@vitejs/plugin-react](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react) uses [Oxc](https://oxc.rs)
- [@vitejs/plugin-react-swc](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react-swc) uses [SWC](https://swc.rs/)

## React Compiler

The React Compiler is enabled on this template. See [this documentation](https://react.dev/learn/react-compiler) for more information.

Note: This will impact Vite dev & build performances.
You can also try [the experimental native React Compiler support in plugin-react](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react/README.md#rust-react-compiler) by using `compiler: true` in the plugin options instead of using the Babel plugin.

## Expanding the ESLint configuration

If you are developing a production application, we recommend updating the configuration to enable type-aware lint rules:

```js
export default defineConfig([
  globalIgnores(['dist']),
  {
    files: ['**/*.{ts,tsx}'],
    extends: [
      // Other configs...

      // Remove tseslint.configs.recommended and replace with this
      tseslint.configs.recommendedTypeChecked,
      // Alternatively, use this for stricter rules
      tseslint.configs.strictTypeChecked,
      // Optionally, add this for stylistic rules
      tseslint.configs.stylisticTypeChecked,

      // Other configs...
    ],
    languageOptions: {
      parserOptions: {
        project: ['./tsconfig.node.json', './tsconfig.app.json'],
        tsconfigRootDir: import.meta.dirname,
      },
      // other options...
    },
  },
])

```

You can also install [eslint-plugin-react-x](https://npmx.dev/package/eslint-plugin-react-x) and [eslint-plugin-react-dom](https://npmx.dev/package/eslint-plugin-react-dom) for React-specific lint rules:

```js
// eslint.config.js
import reactX from 'eslint-plugin-react-x'
import reactDom from 'eslint-plugin-react-dom'

export default defineConfig([
  globalIgnores(['dist']),
  {
    files: ['**/*.{ts,tsx}'],
    extends: [
      // Other configs...
      // Enable lint rules for React
      reactX.configs['recommended-typescript'],
      // Enable lint rules for React DOM
      reactDom.configs.recommended,
    ],
    languageOptions: {
      parserOptions: {
        project: ['./tsconfig.node.json', './tsconfig.app.json'],
        tsconfigRootDir: import.meta.dirname,
      },
      // other options...
    },
  },
])

```
