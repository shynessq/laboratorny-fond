'use strict';
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const types = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css' };
const port = Number(process.argv[2] || 4173);
const server = http.createServer((req, res) => {
    let route;
    try {
        route = decodeURIComponent(new URL(req.url, 'http://localhost').pathname);
    }
    catch {
        res.writeHead(400).end();
        return;
    }
    const file = route === '/' ? 'index.html' : route.slice(1);
    if (!/^[a-z-]+\.(html|js|css)$/.test(file)) {
        res.writeHead(404).end();
        return;
    }
    fs.readFile(path.join(__dirname, file), (err, data) => {
        if (err) {
            res.writeHead(404).end();
            return;
        }
        res.writeHead(200, { 'Content-Type': types[path.extname(file)] + '; charset=utf-8', 'Cache-Control': 'no-store' });
        res.end(data);
    });
});
server.on('error', err => {
    console.error(err.message);
    process.exitCode = 1;
});
server.listen(port, '127.0.0.1', () => console.log('Лабораторный фонд · http://127.0.0.1:' + port + '/'));
