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
  const step = button('Run one task', () => send('step'))
  const stop = button('Stop now', () => send('interrupt', {project: state.project}))
  const boardStop = button('Stop now', () => send('interrupt', {project: state.project}))
  boardStop.id = 'board-stop'
  const stopAll = button('Stop all projects', () => {
    if (confirm('Block new work and signal all runs to stop? You must remove the global STOP file manually to allow new runs.')) send('stop-all')
  })
  const flow = make('div', {id: 'flow-controls'}, start, step, pause, stop)
  const quit = button('Shut down workspace', () => send('quit'))
  const opener = button('Open workspace', () => { dialog.showModal(); refresh() })
  const name = make('input', {placeholder: 'my-app', maxlength: 64})
  const repo = make('input', {placeholder: '~/code/my-app'})
  const base = make('input', {value: 'main'})
  const test = make('input', {value: 'python -m pytest -q'})
  const register = button('Register project', () => send('register', {
    project: name.value.trim(), repo: repo.value.trim(), base: base.value.trim(), test: test.value.trim()
  }))
  const onboarding = make('details', {id: 'register-project'}, make('summary', {}, 'Add a local project'),
    make('label', {}, 'Project name', name), make('label', {}, 'Repository path', repo),
    make('label', {}, 'Local branch', base), make('label', {}, 'Test command inside the container', test),
    make('p', {}, 'Creates new settings using the Python template. Review the Containerfile and project settings before building.'),
    register)
  const diagnostics = make('pre', {'aria-live': 'polite'})
  const doctor = button('Check setup', () => send('doctor'))
  const build = button('Build test image', () => {
    if (confirm('Build the configured Containerfile for ' + project.value + '? This can download dependencies and run build steps.')) send('image')
  })
  const setup = make('details', {}, make('summary', {}, 'Project setup'), make('div', {}, doctor, build), diagnostics)
  const question = make('input', {maxlength: 500, placeholder: 'Status, budget, why is task 2 blocked?'})
  const ask = button('Ask', () => send('ask', {text: question.value}))
  const reply = make('section', {id: 'workspace-reply', 'aria-live': 'polite'})
  const clearReply = () => reply.replaceChildren()
  question.addEventListener('input', clearReply)
  question.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.isComposing) ask.click() })
  function showReply(answer) {
    clearReply()
    reply.append(make('p', {}, answer.text))
    const op = answer.proposal
    if (op && ['prioritize', 'pause', 'plan', 'start', 'step', 'interrupt'].includes(op.action)) {
      const selected = project.value
      reply.append(button('Confirm for ' + selected, () => {
        if (project.value === selected) { clearReply(); send(op.action, op) }
      }), button('Cancel', clearReply))
    }
  }
  const heartbeat = make('small', {})
  const dialog = make('dialog', {id: 'workspace', 'aria-label': 'Workspace'},
    make('div', {}, make('h1', {}, 'Workspace'), button('Close', () => dialog.close())),
    onboarding, make('label', {}, 'Project', project),
    flow, error, message, heartbeat, setup,
    make('label', {}, 'Ask Roastloop', question), make('div', {}, ask), reply,
    make('small', {}, 'Try Queue, Budget, Prioritise task 2, Run one task or Stop now.'),
    make('label', {}, 'Goal', goal),
    make('div', {}, plan),
    make('p', {}, 'Uses your agent budget. Review the proposed tasks here before starting the queue.'),
    make('details', {}, make('summary', {}, 'Write tasks manually'), make('label', {}, 'One testable outcome per line', tasks), add),
    make('h2', {}, 'Project queue'), queue, goals,
    make('p', {}, 'Start runs the full queue in order. Goals can trigger reviewed follow-up tasks. Your agent costs, approval rules and any configured automatic shipping apply.'),
    make('div', {}, stopAll, quit))
  $('brand').after(opener, boardStop)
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
    if (!names.length) onboarding.open = true
    if (names.join() !== Array.from(project.options, o => o.value).join()) {
      const prior = project.value
      project.replaceChildren(...names.map(n => make('option', {}, n)))
      project.value = names.includes(prior) ? prior : state.project || names[0]
      if (project.selectedIndex < 0) project.selectedIndex = 0
    }
    project.disabled = busy || !names.length
    register.disabled = busy || state.active
    setup.hidden = !names.length
    doctor.disabled = build.disabled = busy || state.active || state.stopped
    diagnostics.textContent = state.diagnostics[project.value] || ''
    ask.disabled = question.disabled = busy || !names.length
    heartbeat.textContent = state.active && state.heartbeat ? 'Worker heartbeat · ' + new Date(state.heartbeat).toLocaleTimeString() : ''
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
    if (!state.active && !state.queues[followProject]?.some(i => i.state === 'doing')) followProject = null
    const running = state.active && !['doctor', 'image'].includes(state.mode)
    start.hidden = step.hidden = state.active || state.stopped
    step.disabled = start.disabled || !items.length
    pause.hidden = !running || state.mode === 'paused' || state.stopped
    stop.hidden = boardStop.hidden = !running || state.stopped || state.planning
    stop.disabled = boardStop.disabled = busy
    stop.className = stopAll.className = 'danger'
    stopAll.disabled = busy || state.stopped
    stop.title = boardStop.title = 'Interrupt work on ' + state.project + ' and pause its queue'
    boardStop.textContent = 'Stop ' + state.project + ' now'
    if (running && project.value !== state.project) stop.textContent = 'Stop ' + state.project + ' now'
    else stop.textContent = 'Stop now'
    if (state.mode === 'paused' && !state.active && items.length && state.project === project.value) start.textContent = 'Resume queue'
    pause.disabled = busy || !state.active || project.value !== state.project || ['doctor', 'image'].includes(state.mode)
    quit.disabled = busy || state.active
    opener.textContent = state.active ? 'Workspace · ' + state.project : 'Open workspace'
    const signature = JSON.stringify([project.value, items, results, state.active])
    if (signature === previousQueue) return
    previousQueue = signature
    goals.hidden = !results.length
    goals.replaceChildren(make('h2', {}, 'Goal checks'), ...results.slice().reverse().map(goalResult))
    queue.replaceChildren(...items.map((i, index) => make('li', {},
      make('small', {}, [i.goal, i.depth ? 'Follow-up to #' + i.parent : '', i.state].filter(Boolean).join(' · ')), details(i),
      i.state === 'doing' && i.run && button('View run', () => { choose(i.run); dialog.close() }),
      i.state === 'todo' && !state.active && index > 0 && button('Move to front', () => send('prioritize', {id: i.id})),
      i.state === 'todo' && !state.active && button('Remove', () => send('remove', {id: i.id})))))
    if (!items.length) queue.textContent = 'No pending tasks'
  }
  project.onchange = () => { clearReply(); question.value = ''; render() }
  async function refresh() {
    if (busy || !dialog.isConnected) return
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
      if (action === 'start' || action === 'step') followProject = body.project
      if (action === 'register') {
        onboarding.open = false
        setup.open = true
        name.value = repo.value = ''
        project.replaceChildren()
        project.onchange()
      }
      if (action === 'ask') showReply(body.reply)
      else clearReply()
      if (action === 'queue') goal.value = tasks.value = ''
    } catch (e) { error.textContent = e.message; if (!dialog.open && dialog.isConnected) dialog.showModal() }
    finally { busy = false; render() }
  }
  setInterval(refresh, 2500)
  opener.click()
})()
