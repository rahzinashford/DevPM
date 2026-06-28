/* DevPM — Main JavaScript */

// ============================================
// LOADING STATE UTILITY — double-click protection
// ============================================
/**
 * withLoading(btn, asyncFn)
 * Disables btn, runs asyncFn(), re-enables on completion or failure.
 * Optionally adds a spinner class while running.
 */
async function withLoading(btn, asyncFn) {
    if (!btn || btn.disabled) return;
    btn.disabled = true;
    btn.classList.add('btn-loading');
    try {
        await asyncFn();
    } finally {
        btn.disabled = false;
        btn.classList.remove('btn-loading');
    }
}

// ============================================
// TIMER HELPERS (global scope — used by templates)
// ============================================
let _activeTimerInterval = null;

function _startTimerDisplay(displayEl, startedAt) {
    if (_activeTimerInterval) clearInterval(_activeTimerInterval);
    function tick() {
        const secs = Math.floor((Date.now() - startedAt) / 1000);
        const h = Math.floor(secs / 3600);
        const m = Math.floor((secs % 3600) / 60);
        const s = secs % 60;
        displayEl.textContent = h > 0
            ? `${h}:${String(m).padStart(2,'0')}:${String(s).padStart(2,'0')}`
            : `${String(m).padStart(2,'0')}:${String(s).padStart(2,'0')}`;
    }
    tick();
    _activeTimerInterval = setInterval(tick, 1000);
}

window.toggleTimer = function(taskId, btn) {
    const isRunning = btn.dataset.running === 'true';
    const display = document.getElementById('timerDisplay-' + taskId);
    const navDot = document.getElementById('navTimerDot');

    withLoading(btn, async () => {
        if (isRunning) {
            try {
                const r = await fetch('/time/stop/' + taskId, {
                    method: 'POST',
                    headers: { 'X-Requested-With': 'XMLHttpRequest' }
                });
                const data = await r.json();
                if (data.success) {
                    btn.dataset.running = 'false';
                    btn.textContent = '▷';
                    btn.title = 'Start timer';
                    btn.classList.remove('timer-running');
                    if (display) { display.style.display = 'none'; display.textContent = ''; }
                    if (_activeTimerInterval) { clearInterval(_activeTimerInterval); _activeTimerInterval = null; }
                    if (navDot) navDot.style.display = 'none';
                    _showTimerToast('Logged: ' + data.duration_display, 'success');
                }
            } catch (_) { _showTimerToast('Failed to stop timer', 'error'); }
        } else {
            document.querySelectorAll('.timer-btn[data-running="true"]').forEach(b => {
                b.dataset.running = 'false'; b.textContent = '▷'; b.title = 'Start timer';
                b.classList.remove('timer-running');
            });
            document.querySelectorAll('.timer-display').forEach(d => { d.style.display = 'none'; d.textContent = ''; });
            if (_activeTimerInterval) { clearInterval(_activeTimerInterval); _activeTimerInterval = null; }
            try {
                const r = await fetch('/time/start/' + taskId, {
                    method: 'POST',
                    headers: { 'X-Requested-With': 'XMLHttpRequest' }
                });
                const data = await r.json();
                if (data.success) {
                    btn.dataset.running = 'true';
                    btn.textContent = '■';
                    btn.title = 'Stop timer';
                    btn.classList.add('timer-running');
                    if (display) { display.style.display = 'inline'; _startTimerDisplay(display, new Date(data.started_at + 'Z')); }
                    if (navDot) navDot.style.display = 'block';
                    _showTimerToast('Timer started', 'success');
                }
            } catch (_) { _showTimerToast('Failed to start timer', 'error'); }
        }
    });
};

function _showTimerToast(msg, type) {
    const el = document.createElement('div');
    el.className = 'kanban-toast kanban-toast-' + type;
    el.textContent = msg;
    document.body.appendChild(el);
    requestAnimationFrame(() => el.classList.add('kanban-toast-visible'));
    setTimeout(() => {
        el.classList.remove('kanban-toast-visible');
        setTimeout(() => el.remove(), 300);
    }, 2500);
}

document.addEventListener('DOMContentLoaded', function () {

    // ============================================
    // SIDEBAR TOGGLE (mobile)
    // ============================================
    const sidebarToggle = document.getElementById('sidebarToggle');
    const sidebar = document.getElementById('sidebar');

    if (sidebarToggle && sidebar) {
        sidebarToggle.addEventListener('click', function () {
            sidebar.classList.toggle('open');
        });

        document.addEventListener('click', function (e) {
            if (sidebar.classList.contains('open') &&
                !sidebar.contains(e.target) &&
                !sidebarToggle.contains(e.target)) {
                sidebar.classList.remove('open');
            }
        });
    }

    // ============================================
    // FLASH AUTO-DISMISS
    // ============================================
    document.querySelectorAll('.flash').forEach(function (el) {
        setTimeout(function () {
            el.style.opacity = '0';
            el.style.transform = 'translateY(-6px)';
            el.style.transition = 'all 0.3s ease';
            setTimeout(() => el.remove(), 300);
        }, 4000);
    });

    // ============================================
    // TASK TOGGLE (toggle edit form)
    // ============================================
    window.toggleTaskEdit = function (taskId) {
        const form = document.getElementById('taskEdit-' + taskId);
        if (!form) return;
        const isHidden = form.style.display === 'none' || form.style.display === '';
        document.querySelectorAll('.task-edit-form').forEach(f => f.style.display = 'none');
        form.style.display = isHidden ? 'block' : 'none';
        if (isHidden) {
            const input = form.querySelector('input[type="text"]');
            if (input) input.focus();
        }
    };

    // ============================================
    // COMMAND PALETTE — Brain of DevPM
    // ============================================
    (function () {
        const overlay  = document.getElementById('cmdPaletteOverlay');
        const input    = document.getElementById('cmdInput');
        const results  = document.getElementById('cmdResults');
        const ctxBar   = document.getElementById('cmdContext');
        const ctxLabel = document.getElementById('cmdContextLabel');
        const backBtn  = document.getElementById('cmdBackBtn');
        if (!overlay || !input || !results) return;

        // ---- State ----
        let _data            = null;
        let _items           = [];
        let _active          = -1;
        let _mode            = 'search';      // 'search' | 'pick-project' | 'task-form' | 'timer' | 'notes'
        let _flowType        = null;          // 'task' | 'milestone' | 'switch'
        let _selectedProject = null;
        let _selectedPriority = 'medium';

        // ---- Command definitions ----
        const COMMANDS = [
            { icon: '✦', title: 'Create Task',       sub: 'Action · pick project', action: 'create-task' },
            { icon: '⚑', title: 'Create Milestone',  sub: 'Action · pick project', action: 'create-milestone' },
            { icon: '▷', title: 'Start Timer',        sub: 'Action · pick task',    action: 'start-timer' },
            { icon: '⇄', title: 'Switch Project',     sub: 'Action · pick project', action: 'switch-project' },
            { icon: '⊞', title: 'Open Dashboard',     sub: 'Navigate',              url: '/' },
            { icon: '◷', title: 'Open Today View',    sub: 'Navigate',              url: '/#today-focus' },
            { icon: '⊟', title: 'Open Kanban',        sub: 'Navigate',              url: '/kanban' },
            { icon: '◈', title: 'Go to Projects',     sub: 'Navigate',              url: '/projects' },
            { icon: '+', title: 'New Project',         sub: 'Navigate',              url: '/projects/create' },
            { icon: '≡', title: 'Search Notes',       sub: 'Action · full-text',    action: 'search-notes' },
        ];

        const STATUS_ICONS = {
            planning: '◌', building: '●', testing: '◉',
            deployed: '◈', paused:   '◎', completed: '✓',
        };

        // ---- Data ----
        async function loadData() {
            if (_data) return _data;
            try {
                const r = await fetch('/app/command-data', { headers: { 'X-Requested-With': 'XMLHttpRequest' } });
                _data = await r.json();
            } catch (_) {
                _data = { projects: [], tasks: [], all_tasks: [], notes: [] };
            }
            return _data;
        }

        function fuzzy(str, q) {
            if (!q) return true;
            str = str.toLowerCase(); q = q.toLowerCase();
            let si = 0;
            for (let qi = 0; qi < q.length; qi++) {
                si = str.indexOf(q[qi], si);
                if (si === -1) return false;
                si++;
            }
            return true;
        }

        // ---- DOM helpers ----
        function buildItem(icon, title, sub, badge, badgeCls, action) {
            const el = document.createElement('div');
            el.className = 'cmd-item';
            el.innerHTML = `
                <span class="cmd-item-icon">${icon}</span>
                <div class="cmd-item-body">
                    <div class="cmd-item-title">${title}</div>
                    ${sub ? `<div class="cmd-item-sub">${sub}</div>` : ''}
                </div>
                ${badge ? `<span class="cmd-item-badge ${badgeCls}">${badge}</span>` : ''}
            `;
            el.addEventListener('click', () => action());
            el.addEventListener('mouseenter', () => setActive(_items.indexOf(el)));
            return el;
        }

        function groupLabel(text) {
            const el = document.createElement('div');
            el.className = 'cmd-group-label';
            el.textContent = text;
            return el;
        }

        function setContext(label) {
            if (!ctxBar || !ctxLabel) return;
            ctxBar.style.display = label ? 'flex' : 'none';
            ctxLabel.textContent = label || '';
        }

        // ---- Render modes ----
        async function renderSearch(query) {
            const data = await loadData();
            results.innerHTML = ''; _items = []; _active = -1;
            const q = (query || '').trim();

            const cmdMatches = COMMANDS.filter(c => fuzzy(c.title, q) || fuzzy(c.sub || '', q));
            if (cmdMatches.length) {
                results.appendChild(groupLabel('Commands'));
                cmdMatches.forEach(c => {
                    const el = buildItem(c.icon, c.title, c.sub, null, '', () => {
                        if (c.url)    { close(); window.location.href = c.url; }
                        else          { handleCommand(c.action); }
                    });
                    results.appendChild(el); _items.push(el);
                });
            }

            const projMatches = (data.projects || []).filter(p =>
                fuzzy(p.title, q) || fuzzy(p.type, q) || fuzzy(p.status, q)
            ).slice(0, 5);
            if (projMatches.length) {
                results.appendChild(groupLabel('Projects'));
                projMatches.forEach(p => {
                    const icon = STATUS_ICONS[p.status] || '◌';
                    const sub  = `${p.type ? p.type + ' · ' : ''}${p.status}`;
                    const el = buildItem(icon, p.title, sub, null, '', () => { close(); window.location.href = p.url; });
                    results.appendChild(el); _items.push(el);
                });
            }

            const taskMatches = (data.tasks || []).filter(t =>
                fuzzy(t.title, q) || fuzzy(t.project_title, q)
            ).slice(0, 6);
            if (taskMatches.length) {
                results.appendChild(groupLabel('Open Tasks'));
                taskMatches.forEach(t => {
                    const badge    = t.is_overdue ? 'overdue' : (t.priority !== 'low' ? t.priority : null);
                    const badgeCls = t.is_overdue ? 'cmd-badge-overdue' : `cmd-badge-${t.priority}`;
                    const el = buildItem('◎', t.title, t.project_title ? `in ${t.project_title}` : '', badge, badgeCls,
                        () => { close(); window.location.href = `/projects/${t.project_id}`; });
                    results.appendChild(el); _items.push(el);
                });
            }

            if (q) {
                const noteMatches = (data.notes || []).filter(n =>
                    fuzzy(n.snippet, q) || fuzzy(n.project_title, q)
                ).slice(0, 3);
                if (noteMatches.length) {
                    results.appendChild(groupLabel('Notes'));
                    noteMatches.forEach(n => {
                        const snippet = n.snippet.length > 80 ? n.snippet.slice(0, 80) + '…' : n.snippet;
                        const el = buildItem('≡', n.project_title, snippet, null, '',
                            () => { close(); window.location.href = `/projects/${n.project_id}`; });
                        results.appendChild(el); _items.push(el);
                    });
                }
            }

            if (_items.length === 0) {
                results.innerHTML = `<div class="cmd-empty">No results for "<strong>${q || 'commands'}</strong>"</div>`;
            } else { setActive(0); }
        }

        async function renderPickProject(query) {
            const data = await loadData();
            results.innerHTML = ''; _items = []; _active = -1;
            const q = (query || '').trim();
            const label = _flowType === 'switch'     ? 'Switch to project' :
                          _flowType === 'milestone'   ? 'Create Milestone in...' : 'Create Task in...';
            results.appendChild(groupLabel(label));
            const matches = (data.projects || []).filter(p => !q || fuzzy(p.title, q)).slice(0, 10);
            if (!matches.length) {
                results.innerHTML = '<div class="cmd-empty">No projects found</div>'; return;
            }
            matches.forEach(p => {
                const icon = STATUS_ICONS[p.status] || '◌';
                const el = buildItem(icon, p.title, p.status, null, '', () => {
                    if (_flowType === 'switch') { close(); window.location.href = p.url; return; }
                    _selectedProject = p; _selectedPriority = 'medium'; setMode('task-form');
                });
                results.appendChild(el); _items.push(el);
            });
            setActive(0);
        }

        function renderTaskForm() {
            results.innerHTML = ''; _items = []; _active = -1;
            const titleVal      = input.value.trim();
            const isMilestone   = _flowType === 'milestone';
            const icon          = isMilestone ? '⚑' : '✦';
            const label         = isMilestone ? 'Milestone' : 'Task';
            const priorities    = ['low', 'medium', 'high', 'critical'];

            const pBtns = isMilestone
                ? `<span class="cmd-item-badge cmd-badge-critical">critical</span>`
                : priorities.map(p =>
                    `<button class="cmd-priority-btn${_selectedPriority === p ? ' active' : ''}" data-p="${p}">${p}</button>`
                  ).join('');

            const card = document.createElement('div');
            card.className = 'cmd-task-form';
            card.innerHTML = `
                <div class="cmd-task-preview">
                    <span class="cmd-item-icon">${icon}</span>
                    <div class="cmd-task-preview-body">
                        <div class="cmd-item-title${!titleVal ? ' cmd-placeholder-text' : ''}">${titleVal || 'Type title above…'}</div>
                        <div class="cmd-item-sub">in <strong>${_selectedProject ? _selectedProject.title : ''}</strong></div>
                    </div>
                </div>
                <div class="cmd-priority-row">
                    <span class="cmd-form-label">Priority</span>
                    <div class="cmd-priority-btns">${pBtns}</div>
                </div>
                <button class="cmd-submit-btn" id="cmdSubmitBtn">
                    Create ${label} <kbd>↵</kbd>
                </button>
            `;

            if (!isMilestone) {
                card.querySelectorAll('.cmd-priority-btn').forEach(btn => {
                    btn.addEventListener('click', e => {
                        e.stopPropagation();
                        _selectedPriority = btn.dataset.p;
                        card.querySelectorAll('.cmd-priority-btn').forEach(b => b.classList.remove('active'));
                        btn.classList.add('active');
                        input.focus();
                    });
                });
            }

            const submitBtn = card.querySelector('#cmdSubmitBtn');
            if (submitBtn) submitBtn.addEventListener('click', submitTask);

            results.appendChild(card);
        }

        async function renderTimerPicker(query) {
            const data = await loadData();
            results.innerHTML = ''; _items = []; _active = -1;
            const q = (query || '').trim();
            results.appendChild(groupLabel('Pick a task to track time'));
            const all = (data.all_tasks || []).filter(t =>
                t.status !== 'done' && (!q || fuzzy(t.title, q) || fuzzy(t.project_title, q))
            ).slice(0, 10);
            if (!all.length) {
                results.innerHTML = '<div class="cmd-empty">No open tasks found</div>'; return;
            }
            all.forEach(t => {
                const badge    = t.priority !== 'low' ? t.priority : null;
                const badgeCls = `cmd-badge-${t.priority}`;
                const el = buildItem('▷', t.title, t.project_title ? `in ${t.project_title}` : '', badge, badgeCls,
                    () => startTimerOnTask(t.id, t.title));
                results.appendChild(el); _items.push(el);
            });
            setActive(0);
        }

        async function renderNotes(query) {
            const data = await loadData();
            results.innerHTML = ''; _items = []; _active = -1;
            const q = (query || '').trim();
            results.appendChild(groupLabel('Project Notes'));
            const matches = (data.notes || []).filter(n =>
                !q || fuzzy(n.snippet, q) || fuzzy(n.project_title, q)
            ).slice(0, 8);
            if (!matches.length) {
                results.innerHTML = `<div class="cmd-empty">${q ? `No notes matching "${q}"` : 'No notes yet'}</div>`;
                return;
            }
            matches.forEach(n => {
                const snippet = n.snippet.length > 100 ? n.snippet.slice(0, 100) + '…' : n.snippet;
                const el = buildItem('≡', n.project_title, snippet, null, '',
                    () => { close(); window.location.href = `/projects/${n.project_id}`; });
                results.appendChild(el); _items.push(el);
            });
            setActive(0);
        }

        async function render(query) {
            switch (_mode) {
                case 'search':       return renderSearch(query);
                case 'pick-project': return renderPickProject(query);
                case 'task-form':    return renderTaskForm();
                case 'timer':        return renderTimerPicker(query);
                case 'notes':        return renderNotes(query);
            }
        }

        // ---- Mode transitions ----
        function setMode(mode) {
            _mode = mode;
            input.value = '';

            const labels = {
                'pick-project': _flowType === 'switch'   ? 'Switch Project'    :
                                _flowType === 'milestone' ? 'Create Milestone'  : 'Create Task',
                'task-form':    `${_flowType === 'milestone' ? 'Create Milestone' : 'Create Task'} → ${_selectedProject?.title || ''}`,
                'timer':        'Start Timer',
                'notes':        'Search Notes',
            };
            const placeholders = {
                'search':       'Type a command or search…',
                'pick-project': 'Search projects…',
                'task-form':    _flowType === 'milestone' ? 'Milestone title…' : 'Task title…',
                'timer':        'Search tasks…',
                'notes':        'Search notes…',
            };

            input.placeholder = placeholders[mode] || 'Type a command or search…';
            setContext(labels[mode] || null);
            render('');
            input.focus();
        }

        function handleCommand(action) {
            switch (action) {
                case 'create-task':      _flowType = 'task';      setMode('pick-project'); break;
                case 'create-milestone': _flowType = 'milestone'; setMode('pick-project'); break;
                case 'start-timer':      setMode('timer'); break;
                case 'switch-project':   _flowType = 'switch';    setMode('pick-project'); break;
                case 'search-notes':     setMode('notes'); break;
            }
        }

        function goBack() {
            if (_mode === 'task-form') {
                _selectedProject = null;
                setMode('pick-project');
            } else {
                _mode = 'search'; _flowType = null;
                input.placeholder = 'Type a command or search…';
                setContext(null);
                render('');
                input.focus();
            }
        }

        // ---- API actions ----
        async function submitTask() {
            const title = input.value.trim();
            if (!title) { input.placeholder = 'Title is required!'; input.focus(); return; }
            const isMilestone = _flowType === 'milestone';
            const submitBtn = document.getElementById('cmdSubmitBtn');
            await withLoading(submitBtn, async () => {
                try {
                    const r = await fetch('/app/quick-task', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'XMLHttpRequest' },
                        body: JSON.stringify({
                            project_id:   _selectedProject.id,
                            title,
                            priority:     isMilestone ? 'critical' : _selectedPriority,
                            is_milestone: isMilestone,
                        }),
                    });
                    const data = await r.json();
                    if (data.success) {
                        window._cmdInvalidate();
                        close();
                        _showTimerToast(`${isMilestone ? 'Milestone' : 'Task'} created in ${_selectedProject.title}`, 'success');
                    } else {
                        _showTimerToast('Failed to create task', 'error');
                    }
                } catch (_) { _showTimerToast('Failed to create', 'error'); }
            });
        }

        async function startTimerOnTask(taskId, taskTitle) {
            document.querySelectorAll('.timer-btn[data-running="true"]').forEach(b => {
                b.dataset.running = 'false'; b.textContent = '▷'; b.classList.remove('timer-running');
            });
            document.querySelectorAll('.timer-display').forEach(d => { d.style.display = 'none'; d.textContent = ''; });
            if (_activeTimerInterval) { clearInterval(_activeTimerInterval); _activeTimerInterval = null; }
            try {
                const r = await fetch('/time/start/' + taskId, {
                    method: 'POST', headers: { 'X-Requested-With': 'XMLHttpRequest' }
                });
                const data = await r.json();
                if (data.success) {
                    close();
                    const navDot = document.getElementById('navTimerDot');
                    if (navDot) navDot.style.display = 'block';
                    _showTimerToast('Timer started: ' + taskTitle, 'success');
                }
            } catch (_) { _showTimerToast('Failed to start timer', 'error'); }
        }

        // ---- Active item navigation ----
        function setActive(idx) {
            _items.forEach(el => el.classList.remove('cmd-active'));
            if (idx < 0) idx = _items.length - 1;
            if (idx >= _items.length) idx = 0;
            _active = idx;
            if (_items[_active]) {
                _items[_active].classList.add('cmd-active');
                _items[_active].scrollIntoView({ block: 'nearest' });
            }
        }

        // ---- Open / close ----
        function open() {
            _mode = 'search'; _flowType = null; _selectedProject = null; _selectedPriority = 'medium';
            input.placeholder = 'Type a command or search…';
            setContext(null);
            overlay.classList.add('cmd-open');
            overlay.setAttribute('aria-hidden', 'false');
            input.value = '';
            input.focus();
            render('');
        }

        function close() {
            overlay.classList.remove('cmd-open');
            overlay.setAttribute('aria-hidden', 'true');
            _mode = 'search'; _flowType = null; _selectedProject = null;
            input.value = ''; results.innerHTML = '';
            _items = []; _active = -1;
            setContext(null);
        }

        // ---- Event listeners ----
        let _debounce = null;
        input.addEventListener('input', function () {
            if (_mode === 'task-form') { renderTaskForm(); return; }
            clearTimeout(_debounce);
            _debounce = setTimeout(() => render(this.value), 80);
        });

        input.addEventListener('keydown', function (e) {
            if (e.key === 'ArrowDown')  { e.preventDefault(); setActive(_active + 1); }
            if (e.key === 'ArrowUp')    { e.preventDefault(); setActive(_active - 1); }
            if (e.key === 'Enter') {
                e.preventDefault();
                if (_mode === 'task-form') { submitTask(); return; }
                if (_items[_active]) _items[_active].click();
            }
            if (e.key === 'Escape')   { e.preventDefault(); close(); }
            if (e.key === 'Backspace' && input.value === '' && _mode !== 'search') { goBack(); }
        });

        overlay.addEventListener('click', e => { if (e.target === overlay) close(); });
        if (backBtn) backBtn.addEventListener('click', goBack);

        document.addEventListener('keydown', function (e) {
            if ((e.metaKey || e.ctrlKey) && e.key === 'k') {
                e.preventDefault();
                if (overlay.classList.contains('cmd-open')) { close(); } else { open(); }
            }
            if (e.key === 'Escape' && !overlay.classList.contains('cmd-open')) {
                document.querySelectorAll('.dropdown-menu').forEach(m => m.classList.remove('open'));
                document.querySelectorAll('.task-edit-form').forEach(f => f.style.display = 'none');
            }
        });

        const topbarSearch = document.querySelector('.topbar-search');
        if (topbarSearch) topbarSearch.addEventListener('click', e => { e.preventDefault(); open(); });

        window._cmdInvalidate = () => { _data = null; };
    })();

    // ============================================
    // PROGRESS BAR ANIMATION
    // ============================================
    document.querySelectorAll('.progress-bar, .mini-progress-bar').forEach(function (bar) {
        const targetWidth = bar.style.width;
        bar.style.width = '0%';
        setTimeout(function () {
            bar.style.width = targetWidth;
        }, 100);
    });

    // ============================================
    // STATUS BAR ANIMATION
    // ============================================
    document.querySelectorAll('.status-bar').forEach(function (bar) {
        const targetWidth = bar.style.width;
        bar.style.width = '0%';
        setTimeout(function () {
            bar.style.width = targetWidth;
        }, 150);
    });

    // ============================================
    // STAGGER CARD ANIMATION
    // ============================================
    const animatables = document.querySelectorAll('.project-card, .stat-card');
    animatables.forEach(function (el, i) {
        el.style.opacity = '0';
        el.style.transform = 'translateY(12px)';
        setTimeout(function () {
            el.style.transition = 'opacity 0.3s ease, transform 0.3s ease';
            el.style.opacity = '1';
            el.style.transform = 'translateY(0)';
        }, i * 50);
    });

    // ============================================
    // NOTES AUTOSAVE INDICATOR
    // ============================================
    const notesEditor = document.getElementById('notesEditor');
    const saveNotesBtn = document.getElementById('saveNotesBtn');
    if (notesEditor && saveNotesBtn) {
        let originalValue = notesEditor.value;
        notesEditor.addEventListener('input', function () {
            if (this.value !== originalValue) {
                saveNotesBtn.textContent = 'Save*';
            } else {
                saveNotesBtn.textContent = 'Save';
            }
        });
    }

    // ============================================
    // CONFIRM DELETES
    // ============================================
    document.querySelectorAll('[data-confirm]').forEach(function (el) {
        el.addEventListener('click', function (e) {
            if (!confirm(this.dataset.confirm)) {
                e.preventDefault();
                e.stopPropagation();
            }
        });
    });

    // ============================================
    // SEARCH PAGE: autofocus
    // ============================================
    const searchInput = document.querySelector('.search-input-lg');
    if (searchInput) {
        searchInput.focus();
        const val = searchInput.value;
        searchInput.value = '';
        searchInput.value = val;
    }

    // ============================================
    // DASHBOARD LAYOUT TOGGLE
    // ============================================
    (function () {
        const container = document.getElementById('recentProjectsList');
        const toggleBtns = document.querySelectorAll('[data-layout-btn]');
        if (!container || !toggleBtns.length) return;

        const S = window.DEVPM_SETTINGS || {};
        const saved = localStorage.getItem('devpm_dash_layout') || S.default_layout || 'list';

        function setLayout(layout) {
            container.classList.remove('layout-list', 'layout-grid');
            container.classList.add('layout-' + layout);
            localStorage.setItem('devpm_dash_layout', layout);
            toggleBtns.forEach(b => b.classList.toggle('active', b.dataset.layoutBtn === layout));
        }

        toggleBtns.forEach(b => b.addEventListener('click', () => setLayout(b.dataset.layoutBtn)));
        setLayout(saved);
    })();

    // ============================================
    // POMODORO TIMER
    // ============================================
    (function () {
        const S = window.DEVPM_SETTINGS || {};
        const DURATIONS = {
            focus: (S.pomodoro_duration || 25) * 60,
            short: (S.short_break_duration || 5) * 60,
            long:  (S.long_break_duration || 15) * 60,
        };

        const widget   = document.getElementById('pomodoroWidget');
        const trigger  = document.getElementById('pomodoroTrigger');
        const closeBtn = document.getElementById('pomodoroClose');
        const display  = document.getElementById('pomodoroDisplay');
        const sessLabel = document.getElementById('pomodoroSession');
        const startBtn  = document.getElementById('pomodoroStart');
        const resetBtn  = document.getElementById('pomodoroReset');
        const modeBtns  = document.querySelectorAll('.pomo-mode');
        const dots = ['pomoDot1','pomoDot2','pomoDot3','pomoDot4'].map(id => document.getElementById(id));

        if (!widget || !trigger) return;

        let _mode      = 'focus';
        let _session   = 1;
        let _remaining = DURATIONS.focus;
        let _running   = false;
        let _interval  = null;

        function fmt(s) {
            const m = Math.floor(s / 60);
            const sec = s % 60;
            return `${String(m).padStart(2,'0')}:${String(sec).padStart(2,'0')}`;
        }

        function updateDisplay() {
            if (display) display.textContent = fmt(_remaining);
            document.title = _running
                ? `${fmt(_remaining)} · Pomodoro — DevPM`
                : document.title.replace(/^\d+:\d+ · Pomodoro — /, '');
        }

        function updateDots() {
            dots.forEach((d, i) => { if (d) d.classList.toggle('active', i < _session); });
        }

        function updateSessionLabel() {
            if (!sessLabel) return;
            if (_mode === 'focus')      sessLabel.textContent = `Session ${_session} of 4`;
            else if (_mode === 'short') sessLabel.textContent = 'Short Break';
            else                        sessLabel.textContent = 'Long Break';
        }

        function setMode(mode) {
            _mode = mode;
            _remaining = DURATIONS[mode];
            _running = false;
            if (_interval) { clearInterval(_interval); _interval = null; }
            modeBtns.forEach(b => b.classList.toggle('active', b.dataset.mode === mode));
            if (startBtn) startBtn.textContent = '▷ Start';
            updateDisplay();
            updateSessionLabel();
        }

        function beep() {
            try {
                const ctx = new (window.AudioContext || window.webkitAudioContext)();
                const osc = ctx.createOscillator();
                const gain = ctx.createGain();
                osc.connect(gain);
                gain.connect(ctx.destination);
                osc.frequency.value = 880;
                gain.gain.setValueAtTime(0.3, ctx.currentTime);
                gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.8);
                osc.start(ctx.currentTime);
                osc.stop(ctx.currentTime + 0.8);
            } catch (e) {}
        }

        function notify(title, body) {
            if ('Notification' in window && Notification.permission === 'granted') {
                new Notification(title, { body });
            }
        }

        function onComplete() {
            beep();
            _running = false;
            if (_interval) { clearInterval(_interval); _interval = null; }
            if (startBtn) startBtn.textContent = '▷ Start';

            if (_mode === 'focus') {
                if (_session >= 4) {
                    notify('Pomodoro complete!', 'Great work — take a long break!');
                    _session = 1;
                    setMode('long');
                } else {
                    notify('Pomodoro complete!', 'Take a short break.');
                    _session++;
                    setMode('short');
                }
                updateDots();
            } else {
                notify('Break over!', 'Time to focus again.');
                setMode('focus');
            }
        }

        function tick() {
            if (_remaining <= 0) { onComplete(); return; }
            _remaining--;
            updateDisplay();
        }

        function toggleStart() {
            if (_running) {
                _running = false;
                if (_interval) { clearInterval(_interval); _interval = null; }
                if (startBtn) startBtn.textContent = '▷ Resume';
            } else {
                _running = true;
                _interval = setInterval(tick, 1000);
                if (startBtn) startBtn.textContent = '⏸ Pause';
                if ('Notification' in window && Notification.permission === 'default') {
                    Notification.requestPermission();
                }
            }
        }

        if (trigger) trigger.addEventListener('click', () => {
            widget.style.display = (widget.style.display === 'none' || !widget.style.display) ? 'flex' : 'none';
        });
        if (closeBtn) closeBtn.addEventListener('click', () => { widget.style.display = 'none'; });
        if (startBtn) startBtn.addEventListener('click', toggleStart);
        if (resetBtn) resetBtn.addEventListener('click', () => {
            _running = false;
            if (_interval) { clearInterval(_interval); _interval = null; }
            _remaining = DURATIONS[_mode];
            if (startBtn) startBtn.textContent = '▷ Start';
            updateDisplay();
        });
        modeBtns.forEach(b => b.addEventListener('click', () => { if (!_running) setMode(b.dataset.mode); }));

        updateDisplay();
        updateDots();
        updateSessionLabel();
    })();

    // ============================================
    // TIMER REMINDER & IDLE REMINDER
    // ============================================
    (function () {
        const S = window.DEVPM_SETTINGS || {};
        if (!S.timer_reminder && !S.idle_reminder) return;

        if ('Notification' in window && Notification.permission === 'default') {
            Notification.requestPermission();
        }

        function sendNotif(title, body) {
            if ('Notification' in window && Notification.permission === 'granted') {
                new Notification(title, { body });
            } else {
                _showTimerToast(title, 'success');
            }
        }

        async function isTimerRunning() {
            try {
                const r = await fetch('/time/running', { headers: { 'X-Requested-With': 'XMLHttpRequest' } });
                const data = await r.json();
                return !!data.running;
            } catch (e) {
                return false;
            }
        }

        let _lastActivity = Date.now();
        let _idleNotified = false;

        if (S.idle_reminder) {
            ['mousemove', 'keydown', 'click', 'scroll'].forEach(evt => {
                document.addEventListener(evt, () => {
                    _lastActivity = Date.now();
                    _idleNotified = false;
                }, { passive: true });
            });

            setInterval(async () => {
                if (!await isTimerRunning()) { _idleNotified = false; return; }
                const idleMs = Date.now() - _lastActivity;
                if (idleMs > 10 * 60 * 1000 && !_idleNotified) {
                    sendNotif('Idle detected', "You've been idle for 10+ minutes — still tracking time?");
                    _idleNotified = true;
                }
            }, 60 * 1000);
        }

        if (S.timer_reminder) {
            setInterval(async () => {
                if (await isTimerRunning()) {
                    sendNotif('Timer still running', 'You have an active task timer running in DevPM.');
                }
            }, 30 * 60 * 1000);
        }
    })();

    // ============================================
    // TIME TRACKING — restore running state on page load
    // ============================================
    fetch('/time/running', { headers: { 'X-Requested-With': 'XMLHttpRequest' } })
        .then(r => r.json())
        .then(data => {
            const navDot = document.getElementById('navTimerDot');
            if (data.running) {
                if (navDot) navDot.style.display = 'block';
                const taskId = data.task_id;
                if (taskId) {
                    const btn = document.querySelector(`.timer-btn[data-task-id="${taskId}"]`);
                    const display = document.getElementById('timerDisplay-' + taskId);
                    if (btn) {
                        btn.dataset.running = 'true';
                        btn.textContent = '■';
                        btn.title = 'Stop timer';
                        btn.classList.add('timer-running');
                    }
                    if (display) {
                        display.style.display = 'inline';
                        _startTimerDisplay(display, new Date(data.started_at + 'Z'));
                    }
                }
            }
        }).catch(() => {});
});
