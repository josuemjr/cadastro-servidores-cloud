/**
 * Cadastro de Servidores - App JavaScript
 */
document.addEventListener('DOMContentLoaded', () => {
    initTheme();
    initSidebar();
    initDataTables();
    initFormSectionNav();
    initPrintHandlers();
    initAutoShutdown();
    initMatriculasShortcut();
    initConfirmDialogs();
});

function getPreferredTheme() {
    const saved = localStorage.getItem('theme');
    if (saved === 'light' || saved === 'dark') return saved;
    return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
}

function applyTheme(theme) {
    document.documentElement.setAttribute('data-bs-theme', theme);
    updateThemeIcon(theme);
    window.dispatchEvent(new CustomEvent('themechange', { detail: { theme } }));
}

function initTheme() {
    const theme = getPreferredTheme();
    applyTheme(theme);

    document.querySelectorAll('#themeToggle').forEach((toggle) => {
        toggle.addEventListener('click', () => {
            const current = document.documentElement.getAttribute('data-bs-theme') || 'light';
            const next = current === 'dark' ? 'light' : 'dark';
            localStorage.setItem('theme', next);
            applyTheme(next);
        });
    });

    window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', (e) => {
        if (localStorage.getItem('theme')) return;
        applyTheme(e.matches ? 'dark' : 'light');
    });
}

function updateThemeIcon(theme) {
    document.querySelectorAll('#themeToggle').forEach((toggle) => {
        toggle.innerHTML = theme === 'dark'
            ? '<i class="bi bi-sun"></i>'
            : '<i class="bi bi-moon-stars"></i>';
        toggle.setAttribute('aria-label', theme === 'dark' ? 'Usar tema claro' : 'Usar tema escuro');
        toggle.title = theme === 'dark' ? 'Tema claro' : 'Tema escuro';
    });
}

function cssVar(name, fallback) {
    const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
    return value || fallback;
}

function getChartTheme() {
    const dark = document.documentElement.getAttribute('data-bs-theme') === 'dark';
    return {
        dark,
        text: cssVar('--fluent-text', dark ? '#E8EEF6' : '#1B2430'),
        muted: cssVar('--fluent-text-secondary', dark ? '#9AA8BA' : '#5B6B7C'),
        grid: cssVar('--fluent-border', dark ? '#2A3648' : '#D5DEE9'),
        card: cssVar('--fluent-card', dark ? '#151E2E' : '#FFFFFF'),
        doughnutBorder: dark ? '#151E2E' : '#FFFFFF',
        barLabel: dark ? '#E8EEF6' : '#1B2430',
    };
}

function initSidebar() {
    const btn = document.getElementById('sidebarToggle');
    const sidebar = document.getElementById('sidebar');
    if (!btn || !sidebar) return;

    btn.addEventListener('click', () => sidebar.classList.toggle('open'));

    // Mobile: fecha o menu ao escolher um item (ou overlay implícito)
    sidebar.querySelectorAll('a.nav-item').forEach((link) => {
        link.addEventListener('click', () => {
            if (window.matchMedia('(max-width: 991.98px)').matches) {
                sidebar.classList.remove('open');
            }
        });
    });
}

function initConfirmDialogs() {
    const modalEl = document.getElementById('appConfirmModal');
    const msgEl = document.getElementById('appConfirmMessage');
    const okBtn = document.getElementById('appConfirmOk');
    if (!modalEl || !msgEl || !okBtn || typeof bootstrap === 'undefined') return;

    const modal = bootstrap.Modal.getOrCreateInstance(modalEl);
    let pendingForm = null;

    okBtn.addEventListener('click', () => {
        if (!pendingForm) return;
        const form = pendingForm;
        const typedRequired = (form.getAttribute('data-confirm-typed') || '').trim();
        if (typedRequired) {
            const input = form.querySelector('[name="confirmacao"]');
            const typed = (input && input.value ? input.value : '').trim().toUpperCase();
            if (typed !== typedRequired.toUpperCase()) {
                msgEl.textContent = 'Digite ' + typedRequired + ' no campo de confirmação para continuar.';
                return;
            }
        }
        pendingForm = null;
        modal.hide();
        form.dataset.confirmAccepted = '1';
        if (typeof form.requestSubmit === 'function') {
            form.requestSubmit();
        } else {
            form.submit();
        }
    });

    modalEl.addEventListener('hidden.bs.modal', () => {
        pendingForm = null;
    });

    document.addEventListener('submit', (e) => {
        const form = e.target;
        if (!(form instanceof HTMLFormElement)) return;
        const msg = form.getAttribute('data-confirm');
        if (!msg) return;
        if (form.dataset.confirmAccepted === '1') {
            delete form.dataset.confirmAccepted;
            return;
        }
        e.preventDefault();
        e.stopPropagation();
        pendingForm = form;
        msgEl.textContent = msg;
        okBtn.textContent = form.getAttribute('data-confirm-ok') || 'Excluir';
        modal.show();
    }, true);
}

function initDataTables() {
    if (typeof $ === 'undefined' || !$.fn.DataTable) return;

    const dtLanguage = {
        emptyTable: 'Nenhum registro encontrado',
        info: 'Mostrando _START_ a _END_ de _TOTAL_ registros',
        infoEmpty: 'Mostrando 0 a 0 de 0 registros',
        infoFiltered: '(filtrado de _MAX_ registros no total)',
        lengthMenu: 'Mostrar _MENU_ registros',
        loadingRecords: 'Carregando…',
        processing: 'Processando…',
        search: 'Buscar:',
        zeroRecords: 'Nenhum registro correspondente encontrado',
        paginate: {
            first: 'Primeiro',
            last: 'Último',
            next: 'Próximo',
            previous: 'Anterior',
        },
    };

    $('.datatable').each(function () {
        if ($.fn.DataTable.isDataTable(this)) return;

        const colCount = this.querySelectorAll('thead th').length;
        const rows = this.querySelectorAll('tbody tr');
        const valid = Array.from(rows).every(
            (row) => row.querySelectorAll('td').length === colCount
        );
        if (!valid) return;

        const isMatriz = this.classList.contains('datatable-matriz');
        const isPendencias = this.classList.contains('datatable-pendencias');
        // Pendências: exibe todos por padrão (evita parecer que faltam servidores na 2ª página)
        let pageLength = 25;
        if (isMatriz) pageLength = 50;
        if (isPendencias) pageLength = -1;

        const defaultOrderColumn = Number.parseInt(this.dataset.defaultOrderColumn, 10);
        const defaultOrder = Number.isInteger(defaultOrderColumn)
            ? [[defaultOrderColumn, 'asc']]
            : [];
        const options = {
            language: dtLanguage,
            pageLength,
            order: isPendencias ? [[0, 'asc']] : defaultOrder,
            deferRender: true,
            stateSave: false,
        };
        if (isPendencias) {
            options.lengthMenu = [
                [25, 50, 100, -1],
                [25, 50, 100, 'Todos'],
            ];
        }
        $(this).DataTable(options);

        // Marca a linha da grade para o CSS reservar espaço à barra de rolagem
        const $wrapper = $(this).closest('.dataTables_wrapper');
        $wrapper.children('.row').eq(1).addClass('dt-table-scroll');
    });
}

function initFormSectionNav() {
    document.querySelectorAll('.form-section-nav [data-bs-toggle="tab"]').forEach((btn) => {
        btn.addEventListener('shown.bs.tab', () => {
            const nav = btn.closest('.form-section-nav');
            if (!nav) return;
            nav.querySelectorAll('.filter-chip').forEach((c) => c.classList.remove('active'));
            btn.classList.add('active');
        });
    });
}

/** Expande DataTables para imprimir todos os registros; restaura após impressão. */
function initPrintHandlers() {
    const printState = [];

    window.addEventListener('beforeprint', () => {
        if (typeof $ === 'undefined' || !$.fn.DataTable) return;
        document.querySelectorAll('.datatable').forEach((table) => {
            if (!$.fn.DataTable.isDataTable(table)) return;
            const dt = $(table).DataTable();
            printState.push({ table, pageLen: dt.page.len() });
            dt.page.len(-1).draw(false);
        });
    });

    window.addEventListener('afterprint', () => {
        printState.forEach(({ table, pageLen }) => {
            if ($.fn.DataTable.isDataTable(table)) {
                $(table).DataTable().page.len(pageLen).draw(false);
            }
        });
        printState.length = 0;
    });
}

function initAutoShutdown() {
    // Só envia heartbeat quando o servidor local usa AUTO_SHUTDOWN=1
    if (document.documentElement.getAttribute('data-auto-shutdown') !== '1') return;
    const ping = () => {
        if (document.visibilityState === 'hidden') return;
        fetch('/api/heartbeat', { method: 'POST', keepalive: true }).catch(() => {});
    };
    const beacon = () => {
        try {
            navigator.sendBeacon('/api/heartbeat');
        } catch (_) {
            ping();
        }
    };
    ping();
    setInterval(ping, 30000);
    document.addEventListener('visibilitychange', () => {
        if (document.visibilityState === 'visible') ping();
    });
    window.addEventListener('pagehide', beacon);
    window.addEventListener('beforeunload', beacon);
}

function initMatriculasShortcut() {
    function resolveExternalUrl(configured) {
        if (!configured) return '';
        try {
            const u = new URL(configured, window.location.origin);
            const localHosts = ['127.0.0.1', 'localhost'];
            // Em outro PC da rede: troca localhost pelo host do Cadastro
            if (localHosts.includes(u.hostname) && !localHosts.includes(window.location.hostname)) {
                u.hostname = window.location.hostname;
            }
            return u.toString();
        } catch (_) {
            return configured;
        }
    }

    document.querySelectorAll('a.nav-item-external[href]').forEach((link) => {
        link.addEventListener('click', async (e) => {
            e.preventDefault();
            const fallbackUrl = resolveExternalUrl(link.getAttribute('href'));
            let url = fallbackUrl;
            let ok = false;

            try {
                const resp = await fetch('/api/sistemas/matriculas', { cache: 'no-store' });
                const data = await resp.json();
                url = resolveExternalUrl(data.url || fallbackUrl);
                // No servidor, confia no status local; na rede, tenta abrir direto
                const onServer = ['127.0.0.1', 'localhost'].includes(window.location.hostname);
                ok = onServer ? Boolean(data.ok) : Boolean(url);
            } catch (_) {
                ok = Boolean(url) && !['127.0.0.1', 'localhost'].includes(window.location.hostname);
            }

            if (ok && url) {
                window.open(url, '_blank', 'noopener,noreferrer');
                return;
            }

            window.alert(
                'O Registro de Matrículas não está em execução.\n\n'
                + 'No PC servidor, execute "Iniciar Ambos os Sistemas.bat"\n'
                + 'e tente novamente.\n\n'
                + `Endereço esperado: ${url || 'http://127.0.0.1:8000/login'}`,
            );
        });
    });
}
