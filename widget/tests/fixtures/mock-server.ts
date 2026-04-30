import * as http from 'http';
import * as fs from 'fs';
import * as path from 'path';

const PORT = 8001;
const FIXTURES = path.join(__dirname, 'api-responses');

function getFixture(prompt: string): object {
  const lower = prompt.toLowerCase();
  if (lower.includes('table') || lower.includes('list') || lower.includes('show')) {
    return JSON.parse(fs.readFileSync(path.join(FIXTURES, 'table.json'), 'utf8')) as object;
  }
  if (lower.includes('clarif') || lower.includes('which') || lower.includes('unclear')) {
    return JSON.parse(fs.readFileSync(path.join(FIXTURES, 'clarification.json'), 'utf8')) as object;
  }
  if (lower.includes('error') || lower.includes('fail') || lower.includes('break')) {
    return JSON.parse(fs.readFileSync(path.join(FIXTURES, 'error.json'), 'utf8')) as object;
  }
  if (lower.includes('kpi') || lower.includes('total') || lower.includes('count')) {
    return JSON.parse(fs.readFileSync(path.join(FIXTURES, 'kpi.json'), 'utf8')) as object;
  }
  return JSON.parse(fs.readFileSync(path.join(FIXTURES, 'bar-chart.json'), 'utf8')) as object;
}

const server = http.createServer((req, res) => {
  const url = req.url ?? '';

  res.setHeader('Access-Control-Allow-Origin', '*');
  res.setHeader('Access-Control-Allow-Methods', 'GET, POST, OPTIONS');
  res.setHeader('Access-Control-Allow-Headers', 'Content-Type, Authorization');

  if (req.method === 'OPTIONS') {
    res.writeHead(204);
    res.end();
    return;
  }

  if (url === '/health') {
    res.writeHead(200, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify({ status: 'ok' }));
    return;
  }

  if (url === '/api/v1/ask' && req.method === 'POST') {
    const auth = req.headers['authorization'] ?? '';
    if (auth.startsWith('Bearer 401')) {
      res.writeHead(401, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ detail: 'Unauthorized' }));
      return;
    }
    if (auth.startsWith('Bearer 500')) {
      res.writeHead(500, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ detail: 'Internal server error' }));
      return;
    }

    let body = '';
    req.on('data', (chunk: Buffer) => { body += chunk.toString(); });
    req.on('end', () => {
      try {
        const parsed = JSON.parse(body) as { prompt: string };
        const fixture = getFixture(parsed.prompt);
        const delay = parsed.prompt.toLowerCase().includes('slow') ? 2000 : 100;
        setTimeout(() => {
          res.writeHead(200, { 'Content-Type': 'application/json', 'X-Request-ID': 'mock-request-id' });
          res.end(JSON.stringify(fixture));
        }, delay);
      } catch {
        res.writeHead(400, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({ detail: 'Bad request' }));
      }
    });
    return;
  }

  res.writeHead(404);
  res.end();
});

server.listen(PORT, () => {
  process.stdout.write(`Mock server running on http://localhost:${PORT}\n`);
});
