const path = require('path');
const webpack = require('webpack');

const explainMode = process.env.WIDGET_EXPLAIN_MODE === 'true';

module.exports = {
  entry: './src/index.ts',
  output: {
    path: path.resolve(__dirname, 'dist'),
    filename: explainMode ? 'ai-chat-widget.explain.umd.js' : 'ai-chat-widget.umd.js',
    library: {
      name: 'AiAnalyticsChat',
      type: 'umd',
      umdNamedDefine: true,
    },
    globalObject: 'this',
  },
  resolve: {
    extensions: ['.ts', '.js'],
  },
  module: {
    rules: [
      {
        test: /\.ts$/,
        use: {
          loader: 'ts-loader',
          options: { transpileOnly: true },
        },
        exclude: /node_modules/,
      },
    ],
  },
  plugins: [
    new webpack.DefinePlugin({
      'process.env.WIDGET_EXPLAIN_MODE': JSON.stringify(String(explainMode)),
    }),
  ],
  devtool: 'inline-source-map',
  devServer: {
    static: [
      { directory: path.resolve(__dirname, 'public') },
      { directory: path.resolve(__dirname, 'dist') },
    ],
    port: 3000,
    open: true,
    hot: true,
  },
  mode: 'development',
};
