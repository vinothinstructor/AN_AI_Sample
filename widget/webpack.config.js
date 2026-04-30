const path = require('path');
const TerserPlugin = require('terser-webpack-plugin');
const webpack = require('webpack');

module.exports = (env, argv) => {
  const target = env?.target ?? 'umd';
  const explainMode = env?.explainMode === 'true' || process.env.WIDGET_EXPLAIN_MODE === 'true';
  const isProd = argv.mode === 'production';

  const outputFilename = {
    umd: 'ai-chat-widget.umd.js',
    esm: 'ai-chat-widget.esm.js',
    min: explainMode ? 'ai-chat-widget.explain.min.js' : 'ai-chat-widget.min.js',
  }[target];

  const libraryTarget = target === 'esm' ? 'module' : 'umd';
  const experiments = target === 'esm' ? { outputModule: true } : {};

  return {
    entry: './src/index.ts',
    output: {
      path: path.resolve(__dirname, 'dist'),
      filename: outputFilename,
      library: target === 'esm' ? undefined : {
        name: 'AiAnalyticsChat',
        type: libraryTarget,
        umdNamedDefine: true,
      },
      globalObject: 'this',
      clean: false,
    },
    experiments,
    resolve: {
      extensions: ['.ts', '.js'],
    },
    module: {
      rules: [
        {
          test: /\.ts$/,
          use: {
            loader: 'ts-loader',
            options: { transpileOnly: false },
          },
          exclude: /node_modules/,
        },
      ],
    },
    plugins: [
      new webpack.DefinePlugin({
        'process.env.WIDGET_EXPLAIN_MODE': JSON.stringify(String(explainMode)),
      }),
      // In prod builds (no explain mode), replace the explain-pane with an
      // empty noop module so it contributes zero bytes to the bundle.
      !explainMode && new webpack.NormalModuleReplacementPlugin(
        /components\/explain-pane/,
        path.resolve(__dirname, 'src/utils/noop.ts'),
      ),
    ].filter(Boolean),
    optimization: {
      minimize: target === 'min',
      minimizer: [
        new TerserPlugin({
          terserOptions: {
            format: { comments: false },
            compress: {
              passes: 2,
              pure_getters: true,
              unsafe_comps: true,
            },
          },
          extractComments: false,
        }),
      ],
    },
    devtool: target === 'min' ? 'source-map' : 'inline-source-map',
    externals: {},
    mode: isProd ? 'production' : 'development',
  };
};
