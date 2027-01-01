// Exercise the actual github-script step locally, with no network or credentials.
const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const { join } = require('node:path')
const { test } = require('node:test')

const workflow = readFileSync(join(__dirname, '../workflows/preview-comment.yaml'), 'utf8')
const AsyncFunction = Object.getPrototypeOf(async () => {}).constructor
const comment = new AsyncFunction('context', 'github', workflow.split('script: |\n')[1])

test('full and partial reruns link only the latest gallery and its images', async () => {
  const source = { id: 7, owner: { login: 'author' } }
  const head = { repo: source, sha: 'abcdef1', ref: 'posts' }
  const context = {
    repo: { owner: 'group', repo: 'site' },
    payload: { workflow_run: { id: 42, conclusion: 'success', head_repository: source, head_sha: head.sha, head_branch: head.ref } },
  }
  const artifacts = [
    { id: 1, name: 'attempt-1-post-previews.html' },
    { id: 2, name: 'attempt-1-post-2-desktop-dark.jpg' },
    { id: 3, name: 'attempt-10-post-previews.html' },
    { id: 4, name: 'attempt-11-post-1-mobile-dark.jpg' },
    { id: 5, name: 'attempt-10-post-1-mobile-dark.jpg' },
    { id: 6, name: 'attempt-10-post-1-desktop-light.jpg' },
    { id: 7, name: 'attempt-9-post-previews.html' },
  ]
  const actions = { listWorkflowRunArtifacts: () => artifacts }
  const comments = []
  const issues = {
    listComments: () => comments,
    createComment: ({ body }) => {
      comments.push({ id: 12, user: { login: 'github-actions[bot]' }, body })
      assert.match(body, /Untrusted fork artifact/)
      assert.deepEqual(body.match(/artifacts\/\d+/g), ['artifacts/3', 'artifacts/6', 'artifacts/4'])
    },
    updateComment: ({ comment_id, body }) => {
      assert.equal(comment_id, 12)
      comments[0].body = body
    },
  }
  const pulls = { list: () => ({ data: [{ number: 8, head }] }) }
  const github = {
    rest: { actions, issues, pulls },
    paginate: fn => fn(),
  }
  await comment(context, github)
  assert.equal(comments.length, 1)
  const run = context.payload.workflow_run
  run.conclusion = 'failure'
  run.id = 43
  await comment(context, github)
  assert.match(comments[0].body, /artifacts\/3/)
  run.id = 42
  await comment(context, github)
  assert.doesNotMatch(comments[0].body, /artifacts\//)
  assert.match(comments[0].body, /Rerun all jobs/)
})
