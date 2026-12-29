// VOI-02: what can be recorded, what the microphone and the API answer, how a text joins the draft.
// Pure functions of src/voice/recording.ts. Written before the implementation (D13).

import assert from 'node:assert/strict'
import { test } from 'node:test'
import { DICTIONARIES } from '../../src/i18n/dictionary.ts'
import {
  apiProblem, joinDraft, MAX_RECORDING_S, microphoneProblem, recordingType,
} from '../../src/voice/recording.ts'

test('the first format both the browser and the API accept', () => {
  assert.equal(recordingType(() => true), 'audio/webm;codecs=opus')   // Chrome, Edge, Firefox
  assert.equal(recordingType((type) => type.startsWith('audio/mp4')), 'audio/mp4')   // Safari
  assert.equal(recordingType((type) => type === 'audio/aac'), null)
})

test('the recording stops before the limit of the API (60 s)', () => {
  assert.ok(MAX_RECORDING_S < 60)
})

test('each refusal of the microphone has its own message', () => {
  const named = (name: string) => Object.assign(new Error('x'), { name })
  assert.equal(microphoneProblem(named('NotAllowedError')), 'denied')
  assert.equal(microphoneProblem(named('SecurityError')), 'denied')
  assert.equal(microphoneProblem(named('NotFoundError')), 'noMicrophone')
  assert.equal(microphoneProblem(named('OverconstrainedError')), 'noMicrophone')
  assert.equal(microphoneProblem(named('NotReadableError')), 'busyMicrophone')
  assert.equal(microphoneProblem(named('AbortError')), 'busyMicrophone')
  assert.equal(microphoneProblem(null), 'failed')
})

test('each error of the route has a message in the language of the screen', () => {
  assert.equal(apiProblem('not_implemented'), 'notAvailable')
  assert.equal(apiProblem('setup_error'), 'notAvailable')
  assert.equal(apiProblem('audio_too_long'), 'tooLong')
  assert.equal(apiProblem('payload_too_large'), 'tooLong')
  assert.equal(apiProblem('rate_limited'), 'rateLimited')
  assert.equal(apiProblem('timeout'), 'timeout')
  assert.equal(apiProblem('api_down'), 'apiDown')
  for (const code of ['provider_error', 'provider_unavailable', 'unsupported_media_type', 'internal_error', 'toString']) {
    assert.equal(apiProblem(code), 'failed', code)
  }
})

test('every problem has a text in both languages', () => {
  const problems = Object.keys(DICTIONARIES.fr.dictation.problems)
  assert.deepEqual(Object.keys(DICTIONARIES.en.dictation.problems), problems)
  for (const lang of ['fr', 'en'] as const) {
    for (const text of Object.values(DICTIONARIES[lang].dictation.problems)) assert.ok(text.length > 10)
  }
})

test('the dictated text never replaces what was typed', () => {
  assert.equal(joinDraft('', 'Quelle marge ?'), 'Quelle marge ?')
  assert.equal(joinDraft('  ', 'Quelle marge ?'), 'Quelle marge ?')
  assert.equal(joinDraft('Pour Sorvenac,', 'quelle marge ?'), 'Pour Sorvenac, quelle marge ?')
  assert.equal(joinDraft('Première ligne\n', 'suite'), 'Première ligne\nsuite')
})
