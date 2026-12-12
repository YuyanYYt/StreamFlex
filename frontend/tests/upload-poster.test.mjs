import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import vm from 'node:vm'
import { computed, reactive, ref } from 'vue'

const read = path => readFileSync(new URL('../src/components/' + path, import.meta.url), 'utf8')
const script = read('admin/AdminUploadsPanel.vue').split('<script setup>')[1].split('</script>')[0]
  .replace(/^import .*$/gm, '')
const demoPoster = read('gallery/posters.js').match(/function isDemoPoster\([^]*?\n\}/)[0]
const auto = char => '/uploads/posters/auto-' + char.repeat(64) + '.jpg'
const video = char => ({ url: char + '.mp4', posterUrl: auto(char) })
const tick = () => new Promise(setImmediate)

// Execute the editor's actual setup with Vue reactivity and no browser or live requests.
function editor(store = {}, get = async () => ({ data: { status: 'READY' } })) {
  const admin = {
    clearVideoIndexJob() {}, fetchDashboard() {}, fetchMedia: async () => ({ items: [] }),
    ...store
  }
  const errors = []
  const ctx = {
    computed, reactive, ref, AbortController, http: { get },
    onBeforeUnmount() {}, onMounted() {}, watch() {}, useRealtimeRefresh() {},
    useRouter: () => ({ replace() {} }), useRoute: () => ({}), usePlaybackAccess: () => ({}),
    useAdminStore: () => admin, useToastStore: () => ({ success() {}, error: msg => errors.push(msg) }),
    debounceRefresh: fn => fn
  }
  const api = vm.runInNewContext(`${demoPoster}\n${script}\n({
    form, posterUrl, applyUploadedVideo, applyUploadItemToForm, useAutoPoster, uploadPoster,
    resumeUpload, clearForm, saveMedia, createEmptyForm, buildStoryIndex, posterStatus
  })`, ctx)
  return {
    ...api, errors,
    load(id, posterUrl) {
      api.applyUploadItemToForm({
        ...api.createEmptyForm(), id, genres: ['剧情'], tags: [], videoUrl: id + '.mp4', posterUrl
      })
    }
  }
}

test('upload and resume select the matching automatic poster and never submit an old frame', async () => {
  const saved = []
  const panel = editor({
    pendingUploadId: 'job', resumeUpload: async () => video('b'),
    createMedia: async payload => {
      saved.push(payload)
      return { ...payload, id: 'c', posterUrl: auto('c') }
    }
  })
  assert.ok(panel.applyUploadedVideo(video('a')).includes('封面'))
  assert.equal(panel.posterUrl.value, auto('a'))
  await panel.resumeUpload()
  assert.equal(panel.posterUrl.value, auto('b'))
  panel.applyUploadedVideo({ url: 'c.mp4', posterUrl: null })
  assert.equal(panel.posterUrl.value, '')
  await panel.saveMedia()
  assert.deepEqual(panel.errors, [])
  assert.equal(saved[0].posterUrl, '')
  assert.equal(panel.posterUrl.value, auto('c'))
})

test('manual URL wins over later video results and can be switched back to the generated frame', async () => {
  let payload
  const panel = editor({ createMedia: async data => {
    payload = data
    return { ...data, id: 'a' }
  } })
  panel.form.posterUrl = ' https://example.com/custom.jpg '
  assert.ok(!panel.applyUploadedVideo(video('a')).includes('封面'))
  assert.equal(panel.posterUrl.value, 'https://example.com/custom.jpg')
  await panel.saveMedia()
  assert.deepEqual(panel.errors, [])
  assert.equal(payload.posterUrl, 'https://example.com/custom.jpg')
  panel.useAutoPoster()
  assert.equal(panel.posterUrl.value, auto('a'))
  panel.form.videoUrl = 'other.mp4'
  assert.equal(panel.posterUrl.value, '')
})

test('a chosen image takes precedence whether the file upload or the video finishes first', async () => {
  for (const imageFirst of [true, false]) {
    let complete
    const panel = editor({ uploadPoster: () => new Promise(resolve => { complete = resolve }) })
    const pending = panel.uploadPoster({ target: { files: [{ type: 'image/jpeg', size: 1200 }] } })
    if (!imageFirst) panel.applyUploadedVideo(video('a'))
    complete({ url: '/uploads/posters/custom.jpg' })
    await pending
    if (imageFirst) panel.applyUploadedVideo(video('a'))
    assert.equal(panel.posterUrl.value, '/uploads/posters/custom.jpg')
    assert.deepEqual(panel.errors, [])
  }
})

test('reopening a draft keeps real artwork, replaces auto frames and ignores demo placeholders', () => {
  const panel = editor()
  panel.load('a', '/images/poster-ocean.svg')
  assert.equal(panel.posterUrl.value, '')
  panel.applyUploadedVideo(video('b'))
  assert.equal(panel.posterUrl.value, auto('b'))
  panel.load('a', auto('a'))
  assert.equal(panel.posterUrl.value, auto('a'))
  panel.applyUploadedVideo(video('b'))
  assert.equal(panel.posterUrl.value, auto('b'))
  panel.load('a', '/uploads/posters/custom.jpg')
  panel.applyUploadedVideo(video('b'))
  assert.equal(panel.posterUrl.value, '/uploads/posters/custom.jpg')
  panel.clearForm()
  assert.equal(panel.posterUrl.value, '')
})

test('background job, resumed upload and manual file callbacks cannot leak into a different draft', async () => {
  let finishJob, finishUpload, finishImage
  const panel = editor({
    pendingUploadId: 'job',
    resumeUpload: () => new Promise(resolve => { finishUpload = resolve }),
    uploadPoster: () => new Promise(resolve => { finishImage = resolve })
  }, () => new Promise(resolve => { finishJob = resolve }))
  panel.load('a', '')
  const resume = panel.resumeUpload()
  const manual = panel.uploadPoster({ target: { files: [{ type: 'image/jpeg', size: 1200 }] } })
  const oldJob = finishJob
  panel.load('b', '')
  oldJob({ data: { status: 'READY', upload: video('a') } })
  finishUpload(video('a'))
  finishImage({ url: '/uploads/posters/old.jpg' })
  await Promise.all([resume, manual])
  assert.equal(panel.posterUrl.value, '')
  assert.equal(panel.form.videoUrl, 'b.mp4')
  panel.form.videoUrl = 'c.mp4'
  finishJob({ data: { status: 'READY', upload: video('b') } })
  await tick()
  assert.equal(panel.posterUrl.value, '')
})

test('a completed rebuild previews its generated image and sends it on save', async () => {
  let saved
  const panel = editor({
    reindexKnowledge: async () => ({ status: 'READY', upload: video('a') }),
    updateMedia: async (id, data) => {
      saved = data
      return { ...data, id }
    }
  })
  panel.load('a', '/images/poster-ocean.svg')
  await tick()
  await panel.buildStoryIndex()
  assert.equal(panel.posterUrl.value, auto('a'))
  assert.equal(panel.posterStatus.value, '已使用自动封面')
  await panel.saveMedia()
  assert.deepEqual(panel.errors, [])
  assert.equal(saved.posterUrl, auto('a'))
})

test('observing an existing build retains any newer custom choice', async () => {
  let complete
  const panel = editor({
    waitForIndexJob: () => new Promise(resolve => { complete = resolve })
  }, async () => ({ data: { jobId: 'in-progress', status: 'RUNNING', stage: 'CATALOG' } }))
  panel.load('b', '')
  await tick()
  panel.form.posterUrl = 'custom.jpg'
  complete({ status: 'READY', upload: video('b') })
  await tick()
  assert.equal(panel.posterUrl.value, 'custom.jpg')
  panel.useAutoPoster()
  assert.equal(panel.posterUrl.value, auto('b'))
})
