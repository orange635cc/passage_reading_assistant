import test from 'node:test';
import assert from 'node:assert/strict';
import {ApiError, describeError} from '../static/js/api.js';

test('server explanation is preserved instead of guessing a file lock', () => {
  const error = new ApiError('E_WRITE_FAILED', '服务器内部错误', null, 500);
  assert.equal(describeError(error), '服务器内部错误（E_WRITE_FAILED）');
  assert.doesNotMatch(describeError(error), /文件.*占用/);
});

test('unknown errors are not classified as filesystem writes', () => {
  const error = new ApiError(null, '响应格式异常');
  assert.equal(error.code, 'E_SERVICE_DOWN');
  assert.match(describeError(error), /响应格式异常/);
});
