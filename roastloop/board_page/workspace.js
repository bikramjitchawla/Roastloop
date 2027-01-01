'use strict'
;(() => {
  const button = (text, onclick) => make('button', {type: 'button', onclick}, text)
  const project = make('select', {'aria-label': 'Project'})
  const goal = make('input', {maxlength: 300, placeholder: 'Improve the portfolio report'})
  const tasks = make('textarea', {rows: 4, placeholder: 'Show the weight of each holding\nFlag positions above 10%\nTest the report with an empty portfolio'})
  const message = make('p', {role: 'status'})
  const error = make('p', {role: 'alert'})
  const queue = make('ol')
  const goals = make('section', {id: 'goal-results'})
  const add = button('Add to queue', () => send('queue', {goal: goal.value, tasks: tasks.value.split('\n').filter(t => t.trim())}))
  const plan = button('Plan with Claude and Codex', () => send('plan', {goal: goal.value}))
  const start = button('Start queue', () => send('start'))
  const pause = button('Pause after run', () => send('pause'))
  const quit = button('Shut down workspace', () => send('quit'))
  const opener = button('Open workspace', () => { dialog.showModal(); refresh() })
  const dialog = make('dialog', {id: 'workspace', 'aria-label': 'Workspace'},
    make('div', {}, make('h1', {}, 'Workspace'), button('Close', () => dialog.close())),
    make('label', {}, 'Project', project),
    make('label', {}, 'Goal', goal),
    make('div', {}, plan),
    make('p', {}, 'Uses your agent budget. Review the proposed tasks here before starting the queue.'),
    make('details', {}, make('summary', {}, 'Write tasks manually'), make('label', {}, 'One testable outcome per line', tasks), add),
    error,
    make('h2', {}, 'Project queue'), queue, goals, message,
    make('p', {}, 'Start runs the full queue in order. Goals can trigger reviewed follow-up tasks. Your agent costs, approval rules and any configured automatic shipping apply.'),
    make('div', {}, start, pause, quit))
  $('brand').after(opener)
  document.body.append(dialog)
  let state, busy = false, version = 0
  let previousQueue
  function details(i) {
    if (!i.review) return make('p', {}, i.title)
    return make('details', {}, make('summary', {}, '#' + i.id + ' · ' + i.title),
      make('p', {}, i.why), make('p', {}, 'Files · ' + i.files.join(', ')),
      i.depends_on.length && make('p', {}, 'Requires · ' + i.depends_on.map(id => '#' + id).join(', ')) || null,
      make('strong', {}, 'Done when'), ...i.done.map(d => make('p', {}, '• ' + d)),
      make('p', {}, 'Codex · ' + i.risk + ' risk · ' + i.review))
  }
  function goalResult(g) {
    const block = make('details', {}, make('summary', {}, g.goal + ' · ' + g.status))
    for (const item of [...g.history].reverse()) {
      block.append(make('strong', {}, item.commit.slice(0, 8) + ' · ' + item.status))
      if (item.reason) block.append(make('p', {}, item.reason))
      for (const check of item.checks) {
        block.append(make('p', {}, (check.met ? 'Met · ' : 'Gap · ') + check.criterion),
          make('p', {}, check.reason), make('code', {}, check.file + ' · ' + check.quote))
      }
    }
    if (!g.history.length) block.append(make('p', {}, 'Checks run after all tasks are approved and integrated.'))
    return block
  }
  function render() {
    if (!state) return
    const names = Object.keys(state.queues)
    if (names.join() !== Array.from(project.options, o => o.value).join()) {
      const prior = project.value
      project.replaceChildren(...names.map(n => make('option', {}, n)))
      project.value = names.includes(prior) ? prior : state.project || names[0]
      if (project.selectedIndex < 0) project.selectedIndex = 0
    }
    const items = state.queues[project.value] || []
    const results = state.goals[project.value] || []
    const checkPending = results.some(g => g.status === 'check pending')
    message.textContent = !names.length ? 'Register a project with roastloop init to begin.' :
      state.stopped ? 'Global STOP is in place.' : [state.project, state.message].filter(Boolean).join(' · ')
    add.disabled = busy || !names.length
    plan.disabled = busy || state.active || state.stopped || !names.length
    pause.textContent = state.planning ? 'Cancel planning' : 'Pause after run'
    start.disabled = busy || state.active || state.stopped || (!items.length && !checkPending)
    start.textContent = checkPending && !items.length ? 'Resume goal checks' : 'Start queue'
    pause.disabled = busy || !state.active
    quit.disabled = busy || state.active
    opener.textContent = state.active ? 'Workspace · ' + state.project : 'Open workspace'
    const signature = JSON.stringify([project.value, items, results, state.active])
    if (signature === previousQueue) return
    previousQueue = signature
    goals.hidden = !results.length
    goals.replaceChildren(make('h2', {}, 'Goal checks'), ...results.slice().reverse().map(goalResult))
    queue.replaceChildren(...items.map(i => make('li', {},
      make('small', {}, [i.goal, i.depth ? 'Follow-up to #' + i.parent : '', i.state].filter(Boolean).join(' · ')), details(i),
      i.state === 'todo' && !state.active && button('Remove', () => send('remove', {id: i.id})))))
    if (!items.length) queue.textContent = 'No pending tasks'
  }
  project.onchange = render
  async function refresh() {
    if (busy || !dialog.open) return
    const current = ++version
    try {
      const snapshot = await get('/workspace')
      if (current === version) { state = snapshot; render() }
    } catch (e) { error.textContent = e.message }
  }
  async function send(action, data = {}) {
    if (busy) return
    busy = true
    ++version
    error.textContent = ''
    render()
    try {
      const r = await fetch('/workspace', {method: 'POST', headers: {'Content-Type': 'application/json', 'X-Board-Key': KEY},
        body: JSON.stringify(action === 'quit' ? {action} : {action, project: project.value, ...data})})
      const body = await r.json()
      if (!r.ok) throw new Error(body.error)
      if (body.closed) { document.body.replaceChildren(make('p', {}, 'Workspace closed. You can close this tab.')); return }
      state = body
      if (action === 'queue') goal.value = tasks.value = ''
    } catch (e) { error.textContent = e.message }
    finally { busy = false; render() }
  }
  setInterval(refresh, 2500)
  opener.click()
})()
