import { defineConfig } from 'vitest/config';

export default defineConfig({
  esbuild: {
    // Required for Lit's @property decorator to work: class fields must NOT use
    // Object.defineProperty which would overwrite the Lit property descriptor.
    tsconfigRaw: {
      compilerOptions: {
        experimentalDecorators: true,
        useDefineForClassFields: false,
      },
    },
  },
  test: {
    environment: 'happy-dom',
    globals: true,
    include: ['tests/unit/**/*.test.ts'],
    coverage: {
      provider: 'v8',
      reporter: ['text', 'html', 'lcov'],
      include: ['src/**/*.ts'],
      exclude: ['src/index.ts'],
      thresholds: {
        lines: 85,
        functions: 85,
        branches: 80,
        statements: 85,
      },
    },
    setupFiles: ['tests/unit/setup.ts'],
  },
  resolve: {
    alias: {
      '@': '/src',
    },
  },
  define: {
    'process.env.WIDGET_EXPLAIN_MODE': JSON.stringify('false'),
  },
});
