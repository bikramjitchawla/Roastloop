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
  const deliveries = make('section', {'aria-label':'Background deliveries'})
  const heartbeat = make('small', {})
  const dialog = make('dialog', {id: 'workspace', 'aria-label': 'Workspace'},
    make('div', {}, make('h1', {}, 'Workspace'), button('Close', () => dialog.close())),
    onboarding, make('label', {}, 'Project', project),
    flow, error, message, deliveries, heartbeat, setup,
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
  // The owner session lives only in this page. The board link alone cannot create one.
  let ownerToken = ''
  const notice = make('p', {role: 'alert'})
  const contents = make('section')
  const heading = make('h2')
  const closeOwner = button('Close', () => panel.close())
  const panel = make('dialog', {id:'owner-panel', 'aria-label':'Owner controls'},
    make('div', {class:'topline'}, heading, closeOwner), contents, notice)
  document.body.append(panel)
  let dialogVersion = 0
  panel.addEventListener('cancel', e => {
    if (panel.classList.contains('saving')) e.preventDefault()
  })
  const lock = button('Lock controls', async () => {
    try { await request({action:'lock'}) } catch (e) { error.textContent = e.message }
    ownerToken = ''
    lock.hidden = true
  })
  lock.hidden = true
  const scan = button('Project knowledge', () => inspect(project.value))
  const settings = button('Models', () => openOwner('Models · ' + project.value, modelForm, project.value))
  setup.before(make('div', {id:'project-tools'}, scan, settings, lock))
  const decision = button('Review decision', () => {
    if (run && moment < 0) openOwner('Owner decision · ' + run.project, decideForm, run.project, run.id)
  })
  decision.id = 'owner-decision'
  decision.hidden = true
  $('headline').parentElement.append(decision)
  document.addEventListener('run-rendered', () => {
    decision.hidden = !run || moment >= 0 || !['ready', 'needs_you'].includes(run.status)
    decision.textContent = run?.status === 'ready' ? 'Approve or reject' : 'Review decision'
  })

  async function request(data) {
    const response = await fetch(data.action === 'scan' ? '/workspace' : '/owner', {
      method:'POST', headers:{'Content-Type':'application/json', 'X-Board-Key':KEY, 'X-Owner':ownerToken},
      body:JSON.stringify(data)
    })
    const result = await response.json()
    if (!response.ok) {
      if (result.error.includes('unlock owner')) { ownerToken = ''; lock.hidden = true }
      throw Error(result.error)
    }
    return result
  }
  function submit(label, fn) {
    const control = button(label, async () => {
      if (panel.classList.contains('saving')) return
      closeOwner.disabled = true
      panel.classList.add('saving')
      notice.textContent = ''
      try {
        const result = await fn()
        if (result?.message) {
          contents.replaceChildren(make('p', {}, result.message))
          refresh()
          update()
        }
      } catch (e) { notice.textContent = e.message }
      finally { closeOwner.disabled = false; panel.classList.remove('saving') }
    })
    return control
  }
  function showOwner(title) {
    dialogVersion++
    heading.textContent = title
    notice.textContent = ''
    contents.replaceChildren()
    if (!panel.open) panel.showModal()
  }
  async function openOwner(title, form, name, id) {
    showOwner(title)
    const version = dialogVersion
    const load = async () => {
      contents.replaceChildren(make('p', {}, 'Loading…'))
      try { await form(name, id, version) } catch (e) {
        if (version !== dialogVersion) return
        contents.replaceChildren()
        notice.textContent = e.message
      }
    }
    if (ownerToken) return load()
    const code = make('input', {type:'password', autocomplete:'off', maxlength:16})
    contents.append(make('p', {}, 'Enter the one-time code printed by roastloop in your own terminal. Run roastloop again for a new code. This tab stays unlocked for 30 minutes. Programs running under your account can bypass pairing and approve changes.'),
      make('label', {}, 'Owner code', code), submit('Unlock', async () => {
        ownerToken = (await request({action:'pair', code:code.value.trim()})).token
        code.value = ''
        lock.hidden = false
        await load()
      }))
    code.focus()
  }
  async function modelForm(name, id, version) {
    const current = await request({action:'settings', project:name})
    if (version !== dialogVersion) return
    const labels = {design:'Claude · planning', build:'Claude · development and tests',
      claude_effort:'Claude effort', review:'Codex · plan and code review', codex_effort:'Codex effort'}
    const fields = {}
    contents.replaceChildren(make('p', {}, 'New runs only. Use model names supported by your installed agents.'))
    for (const [key, label] of Object.entries(labels)) {
      const field = key.endsWith('effort') ? make('select', {},
        ...['','low','medium','high','xhigh','max'].map(v => make('option', {value:v}, v || 'Default'))) : make('input', {maxlength:128})
      field.value = current.values[key]
      fields[key] = field
      contents.append(make('label', {}, label, field))
    }
    contents.append(submit('Save models', () => request({action:'save-models', project:name, revision:current.revision,
      values:Object.fromEntries(Object.entries(fields).map(([k, field]) => [k, field.value.trim()]))})))
  }
  async function inspect(name) {
    showOwner('Project knowledge · ' + name)
    const version = dialogVersion
    contents.append(make('p', {}, 'Reading committed project metadata…'))
    try {
      const result = await request({action:'scan', project:name})
      if (version !== dialogVersion) return
      const boxes = []
      contents.replaceChildren(make('p', {}, 'Base ' + result.commit.slice(0, 8) + ' · Open each section to review it. Only selected sections go to the agents. Saving replaces the previous selection. Clear all to disable.'))
      for (const [file, text] of Object.entries(result.documents)) {
        const check = make('input', {type:'checkbox', value:file})
        check.checked = result.selected.includes(file)
        boxes.push(check)
        contents.append(make('details', {}, make('summary', {}, file), make('pre', {}, text),
          make('label', {}, check, ' Include ' + file)))
      }
      contents.append(make('p', {}, 'Saved outside your repository. Review again after the base commit changes.'),
        button('Review selection', () => {
          const sections = boxes.filter(c => c.checked).map(c => c.value)
          openOwner('Save knowledge · ' + name, () => {
            contents.replaceChildren(make('p', {}, sections.length ? 'Share with both agents on ' + result.commit.slice(0,8) + ' · ' + sections.join(', ') : 'Remove all generated context from future runs.'),
              submit('Confirm selection', () => request({action:'accept-context', project:name, commit:result.commit, revision:result.revision, sections})))
          }, name)
        }))
    } catch (e) {
      if (version !== dialogVersion) return
      contents.replaceChildren()
      notice.textContent = e.message
    }
  }
  async function decideForm(name, id, version) {
    const d = await request({action:'review', project:name, run:id})
    if (version !== dialogVersion) return
    const note = make('textarea', {rows:3, maxlength:4000})
    const sendDecision = (action, extra = {}) => request({action, project:name, run:id, revision:d.revision,
      head:d.head, text:note.value.trim(), ...extra})
    contents.replaceChildren(make('h3', {}, d.title), make('p', {}, d.reason))
    if (d.status === 'ready' && d.gate) {
      const g = d.gate
      const commit = make('input', {maxlength:8, autocomplete:'off'})
      const protectedWord = make('input', {maxlength:9, autocomplete:'off'})
      const delivery = make('input', {type:'checkbox'})
      contents.append(make('code', {}, d.head), make('p', {}, g.size),
        ...g.files.map(f => make('p', {}, f.path + (f.protected ? ' · protected' : '') + (f.test ? ' · existing test' : ''))),
        ...[...g.notes, ...g.problems].map(t => make('p', {}, t)))
      const patch = make('details', {}, make('summary', {}, 'Review diff · ' + d.head.slice(0,8)),
        make('pre', {}, d.patch.diff || 'No text diff available.'))
      patch.open = true
      contents.append(patch)
      if (d.patch.cut || !d.patch.diff) contents.append(make('p', {role:'alert'},
        'Incomplete preview. Inspect the full change with roastloop diff ' + id + ' before approval.'))
      if (!g.problems.length) {
        contents.append(make('label', {}, 'Type ' + d.head.slice(0,8) + ' to approve this commit', commit))
        if (g.files.some(f => f.protected)) contents.append(make('label', {}, 'Type protected to accept protected files', protectedWord))
        if (g.after.length) contents.append(make('label', {}, delivery, ' I also authorize automatic delivery · ' + g.after.join(' · ')))
        contents.append(submit('Approve commit', () => sendDecision('approve', {confirm:commit.value, protected:protectedWord.value, delivery:delivery.checked})))
      }
    }
    for (const q of d.questions) contents.append(make('p', {}, q))
    contents.append(make('label', {}, 'Answer or reason for decision', note))
    if (d.code === 'questions') contents.append(submit('Send answer', () => sendDecision('answer')))
    for (const c of d.choices) {
      contents.append(make('h3', {}, c.id + ' · ' + c.title), make('p', {}, 'Claude · ' + c.claude), make('p', {}, 'Codex · ' + c.codex),
        submit('Require fix', () => sendDecision('rule', {finding:c.id, decision:'fix'})),
        submit('Dismiss finding', () => sendDecision('rule', {finding:c.id, decision:'drop'})))
    }
    const reject = submit('Reject change', () => confirm('Reject this run?') && sendDecision('reject'))
    reject.className = 'danger'
    contents.append(reject)
  }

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
    scan.disabled = settings.disabled = !names.length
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
    const pending = Object.entries(state.deliveries)
    if (pending.length && !state.active && !state.stopped) message.textContent = ''
    deliveries.replaceChildren(...pending.map(([name, text]) => {
      const cancel = button('Stop delivery of ' + name, () => send('stop-delivery', {project:name}))
      cancel.disabled = busy || state.stopped
      cancel.className = 'danger'
      return make('div', {}, make('span', {}, text), cancel)
    }))
    add.disabled = busy || !names.length
    plan.disabled = busy || state.active || state.stopped || !names.length
    pause.textContent = state.planning ? 'Cancel planning' : 'Pause after run'
    start.disabled = busy || state.active || state.stopped || Object.hasOwn(state.deliveries, project.value) || (!items.length && !checkPending)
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
    quit.disabled = busy || state.active || pending.length > 0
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
        await inspect(project.value)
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
