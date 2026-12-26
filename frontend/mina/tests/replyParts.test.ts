import test from 'node:test';
import assert from 'node:assert/strict';

import { replyParts } from '../src/lib/replyParts.ts';

test('a fenced python file becomes a downloadable code file', () => {
  const parts = replyParts('Here is the game:\n\n```python game.py\nimport random\nprint("hi")\n```\n\nRun it with python game.py.');
  const code = parts.find((p) => p.code)?.code;
  assert.equal(code?.name, 'game.py');
  assert.equal(code?.language, 'Python');
  assert.equal(code?.code, 'import random\nprint("hi")');
  assert.ok(parts.some((p) => p.text?.includes('Here is the game')));
});

test('the file name is taken from filename= or title= in the fence', () => {
  const parts = replyParts('```python filename="snake_game.py"\nprint(1)\n```');
  assert.equal(parts.find((p) => p.code)?.code.name, 'snake_game.py');
  const title = replyParts('```js title=app.js\nconsole.log(1)\n```');
  assert.equal(title.find((p) => p.code)?.code.name, 'app.js');
});

test('when the model gives no file name, the request gives a sensible name', () => {
  const game = replyParts('```python\nprint(1)\n```', 'Write a snake game in python language');
  assert.equal(game.find((p) => p.code)?.code.name, 'snake_game.py');
  const calc = replyParts('```js\nconsole.log(1)\n```', 'Make a calculator in js');
  assert.equal(calc.find((p) => p.code)?.code.name, 'calculator.js');
  const plain = replyParts('```python\ndef add(a, b):\n    return a + b\n```', 'Write a Python function add');
  assert.equal(plain.find((p) => p.code)?.code.name, 'main.py');
});

test('unlabelled code is recognised from its content', () => {
  const parts = replyParts('```\n<!DOCTYPE html>\n<html><body>Hi</body></html>\n```', 'make a website');
  const code = parts.find((p) => p.code)?.code;
  assert.equal(code?.language, 'HTML');
  assert.equal(code?.name, 'index.html');
});

test('unsafe paths are stripped from file names', () => {
  const parts = replyParts('```python ../../evil.py\nprint(1)\n```');
  assert.equal(parts.find((p) => p.code)?.code.name, 'evil.py');
});

test('pictures and server files still parse next to code', () => {
  const parts = replyParts('See ![image](/images/pic.png) and [file]chess.py and [ask]\n```python game.py\nprint(1)\n```');
  assert.ok(parts.some((p) => p.image === '/images/pic.png'));
  assert.ok(parts.some((p) => p.file === 'chess.py'));
  assert.ok(parts.some((p) => p.ask));
  assert.ok(parts.some((p) => p.code?.name === 'game.py'));
});
