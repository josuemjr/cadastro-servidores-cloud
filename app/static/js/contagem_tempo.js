/**
 * Contagem de Tempo — lista compacta de períodos + modal de edição.
 */
(function () {
    "use strict";

    const cfgEl = document.getElementById("ct-config");
    if (!cfgEl) return;

    let cfg;
    try {
        cfg = JSON.parse(cfgEl.textContent || "{}");
    } catch (e) {
        return;
    }

    const body = document.getElementById("periodos-body");
    const emptyEl = document.getElementById("periodos-empty");
    const hidden = document.getElementById("periodos_json");
    const form = document.getElementById("form-contagem");
    if (!body || !hidden) return;

    const catalogos = cfg.catalogos || {};
    const cargos = catalogos.cargo_funcao || [];
    const cats = catalogos.cat || [];
    const quadros = catalogos.quadro || [];
    const campos = catalogos.campo || [];
    const labels = cfg.labels_deducao || {};
    const codigos = cfg.codigos_deducao || [];
    const codigosFixos = cfg.codigos_deducao_fixos || [];
    const podeEditar = !!cfg.pode_editar;
    const inicial = cfg.periodos || [];

    const modalEl = document.getElementById("ctPeriodoModal");
    const bsModal = modalEl && window.bootstrap ? new bootstrap.Modal(modalEl) : null;

    function esc(s) {
        return String(s == null ? "" : s)
            .replace(/&/g, "&amp;")
            .replace(/"/g, "&quot;")
            .replace(/</g, "&lt;");
    }

    function fmtData(iso) {
        if (!iso) return "—";
        const m = String(iso).match(/^(\d{4})-(\d{2})-(\d{2})/);
        return m ? m[3] + "/" + m[2] + "/" + m[1] : iso;
    }

    function somaDeducoes(ded) {
        let t = 0;
        Object.keys(ded || {}).forEach(function (k) {
            t += parseInt(ded[k] || 0, 10) || 0;
        });
        return t;
    }

    function emptyPeriodo(origem) {
        const ded = {};
        codigos.forEach(function (c) {
            ded[c] = 0;
        });
        return {
            origem: origem || "comum",
            cargo_funcao: "",
            unidade_escolar: "",
            cat: "",
            quadro: "",
            campo: "",
            inicio: "",
            fim: "",
            dias_informados: null,
            deducoes: ded,
            outros_1_desc: "",
            outros_2_desc: "",
            saldo: null,
            dias_brutos: null,
        };
    }

    let periodos = (inicial || []).map(function (p) {
        const base = emptyPeriodo(p.origem);
        return Object.assign(base, p, {
            deducoes: Object.assign({}, base.deducoes, p.deducoes || {}),
        });
    });

    function syncHidden() {
        hidden.value = JSON.stringify(periodos);
        if (emptyEl) emptyEl.hidden = periodos.length > 0;
        const table = document.getElementById("periodos-table");
        if (table) table.hidden = periodos.length === 0;
    }

    function fillSelect(el, list, selected) {
        if (!el) return;
        let h = '<option value="">—</option>';
        const vals = list.slice();
        if (selected && vals.indexOf(selected) < 0) vals.unshift(selected);
        vals.forEach(function (v) {
            h +=
                '<option value="' +
                esc(v) +
                '"' +
                (v === selected ? " selected" : "") +
                ">" +
                esc(v) +
                "</option>";
        });
        el.innerHTML = h;
    }

    function rebuildDedGrid() {
        const grid = document.getElementById("ct-m-ded-grid");
        if (!grid) return;
        const fixos = codigosFixos.length
            ? codigosFixos
            : codigos.filter(function (c) {
                  return c !== "OUTROS_1" && c !== "OUTROS_2";
              });
        grid.innerHTML = fixos
            .map(function (c) {
                const lab = labels[c] || c;
                return (
                    '<div class="ct-deducao-item" title="' +
                    esc(c + " — " + lab) +
                    '">' +
                    '<div class="ct-ded-code">' +
                    esc(c) +
                    "</div>" +
                    '<input type="number" min="0" class="form-control form-control-sm ct-m-ded" data-cod="' +
                    esc(c) +
                    '" value="0" aria-label="' +
                    esc(c + " — " + lab) +
                    '">' +
                    "</div>"
                );
            })
            .join("");
    }

    function toggleModalEventual() {
        const ev = document.getElementById("ct-m-origem").value === "eventual";
        const ded = document.getElementById("ct-m-deducoes");
        const wrap = document.getElementById("ct-m-dias-wrap");
        if (ded) ded.hidden = ev;
        if (wrap) wrap.hidden = !ev;
    }

    function openModal(idx, origemDefault) {
        if (!bsModal || !podeEditar) return;
        const isNew = idx < 0;
        const p = isNew ? emptyPeriodo(origemDefault || "comum") : periodos[idx];
        document.getElementById("ct-modal-idx").value = String(idx);
        document.getElementById("ctPeriodoModalLabel").textContent = isNew
            ? "Novo período"
            : "Editar período " + (idx + 1);

        document.getElementById("ct-m-origem").value = p.origem || "comum";
        fillSelect(document.getElementById("ct-m-cargo"), cargos, p.cargo_funcao || "");
        fillSelect(document.getElementById("ct-m-cat"), cats, p.cat || "");
        fillSelect(document.getElementById("ct-m-quadro"), quadros, p.quadro || "");
        fillSelect(document.getElementById("ct-m-campo"), campos, p.campo || "");
        document.getElementById("ct-m-unidade").value = p.unidade_escolar || "";
        document.getElementById("ct-m-inicio").value = p.inicio || "";
        document.getElementById("ct-m-fim").value = p.fim || "";
        document.getElementById("ct-m-dias").value =
            p.dias_informados != null ? p.dias_informados : "";

        rebuildDedGrid();
        document.querySelectorAll(".ct-m-ded").forEach(function (inp) {
            inp.value = (p.deducoes && p.deducoes[inp.dataset.cod]) || 0;
        });
        document.getElementById("ct-m-outro1-desc").value = p.outros_1_desc || "";
        document.getElementById("ct-m-outro2-desc").value = p.outros_2_desc || "";
        document.getElementById("ct-m-outro1-dias").value =
            (p.deducoes && p.deducoes.OUTROS_1) || 0;
        document.getElementById("ct-m-outro2-dias").value =
            (p.deducoes && p.deducoes.OUTROS_2) || 0;

        toggleModalEventual();
        bsModal.show();
        setTimeout(function () {
            const first = document.getElementById("ct-m-origem");
            if (first) first.focus();
        }, 200);
    }

    function readModal() {
        const ded = {};
        codigos.forEach(function (c) {
            ded[c] = 0;
        });
        document.querySelectorAll(".ct-m-ded").forEach(function (inp) {
            ded[inp.dataset.cod] = parseInt(inp.value || "0", 10) || 0;
        });
        ded.OUTROS_1 =
            parseInt(document.getElementById("ct-m-outro1-dias").value || "0", 10) || 0;
        ded.OUTROS_2 =
            parseInt(document.getElementById("ct-m-outro2-dias").value || "0", 10) || 0;
        const origem = document.getElementById("ct-m-origem").value;
        const diasEv = document.getElementById("ct-m-dias").value;
        return {
            origem: origem,
            cargo_funcao: document.getElementById("ct-m-cargo").value,
            unidade_escolar: document.getElementById("ct-m-unidade").value,
            cat: document.getElementById("ct-m-cat").value,
            quadro: document.getElementById("ct-m-quadro").value,
            campo: document.getElementById("ct-m-campo").value,
            inicio: document.getElementById("ct-m-inicio").value,
            fim: document.getElementById("ct-m-fim").value,
            dias_informados:
                origem === "eventual" && diasEv !== "" ? parseInt(diasEv, 10) : null,
            deducoes: ded,
            outros_1_desc: document.getElementById("ct-m-outro1-desc").value || "",
            outros_2_desc: document.getElementById("ct-m-outro2-desc").value || "",
        };
    }

    function validatePeriodo(p) {
        if (p.origem === "eventual") {
            if (p.dias_informados == null || p.dias_informados < 0) {
                return "Informe os dias do Professor Eventual.";
            }
            return "";
        }
        if (p.inicio && p.fim && p.fim < p.inicio) {
            return "A data fim não pode ser anterior ao início.";
        }
        return "";
    }

    function redraw() {
        body.innerHTML = "";
        periodos.forEach(function (p, i) {
            const ev = p.origem === "eventual";
            const bruto =
                p.dias_brutos != null
                    ? p.dias_brutos
                    : ev && p.dias_informados != null
                      ? p.dias_informados
                      : "—";
            const dedTotal = ev ? 0 : somaDeducoes(p.deducoes);
            const saldo = p.saldo != null ? p.saldo : bruto;
            const tr = document.createElement("tr");
            tr.className = ev ? "is-eventual" : "";
            tr.innerHTML =
                "<td>" +
                (i + 1) +
                "</td>" +
                "<td>" +
                (ev
                    ? '<span class="badge text-bg-info">Eventual</span>'
                    : '<span class="badge text-bg-secondary">Comum</span>') +
                "</td>" +
                "<td>" +
                esc(fmtData(p.inicio)) +
                " – " +
                esc(fmtData(p.fim)) +
                "</td>" +
                "<td><div class=\"ct-cell-main\">" +
                esc(p.cargo_funcao || "—") +
                '</div><div class="ct-cell-sub">' +
                esc(p.unidade_escolar || "—") +
                "</div></td>" +
                '<td class="text-end">' +
                bruto +
                "</td>" +
                '<td class="text-end">' +
                (ev ? "—" : dedTotal) +
                "</td>" +
                '<td class="text-end fw-semibold">' +
                (saldo != null ? saldo : "—") +
                "</td>" +
                '<td class="td-acoes text-nowrap">' +
                (podeEditar
                    ? '<button type="button" class="btn-table btn-table-buscar ct-edit" data-idx="' +
                      i +
                      '" title="Editar"><i class="bi bi-pencil"></i></button>' +
                      '<button type="button" class="btn-table btn-table-excluir ct-del" data-idx="' +
                      i +
                      '" title="Remover"><i class="bi bi-trash"></i></button>'
                    : "") +
                "</td>";
            body.appendChild(tr);
        });
        syncHidden();
    }

    body.addEventListener("click", function (ev) {
        const editBtn = ev.target.closest(".ct-edit");
        if (editBtn) {
            openModal(parseInt(editBtn.dataset.idx, 10));
            return;
        }
        const delBtn = ev.target.closest(".ct-del");
        if (delBtn) {
            const idx = parseInt(delBtn.dataset.idx, 10);
            if (!confirm("Remover este período?")) return;
            periodos.splice(idx, 1);
            redraw();
        }
    });

    const btnComum = document.getElementById("btn-add-comum");
    const btnEv = document.getElementById("btn-add-eventual");
    if (btnComum)
        btnComum.addEventListener("click", function () {
            openModal(-1, "comum");
        });
    if (btnEv)
        btnEv.addEventListener("click", function () {
            openModal(-1, "eventual");
        });

    const origemSel = document.getElementById("ct-m-origem");
    if (origemSel) origemSel.addEventListener("change", toggleModalEventual);

    const btnSalvar = document.getElementById("ct-m-salvar");
    if (btnSalvar) {
        btnSalvar.addEventListener("click", function () {
            const p = readModal();
            const err = validatePeriodo(p);
            if (err) {
                alert(err);
                return;
            }
            const idx = parseInt(document.getElementById("ct-modal-idx").value, 10);
            if (idx >= 0) periodos[idx] = Object.assign({}, periodos[idx], p);
            else periodos.push(p);
            redraw();
            if (bsModal) bsModal.hide();
        });
    }

    if (form) {
        form.addEventListener("submit", function () {
            syncHidden();
        });
    }

    if (modalEl) {
        modalEl.addEventListener("hidden.bs.modal", function () {
            const trigger = document.getElementById("btn-add-comum");
            if (trigger) trigger.focus();
        });
    }

    redraw();

    // Busca rápida de servidor
    const busca = document.getElementById("ct-busca");
    const box = document.getElementById("ct-busca-resultados");
    let tmr = null;
    if (busca && box) {
        busca.addEventListener("input", function () {
            clearTimeout(tmr);
            const q = busca.value.trim();
            if (q.length < 2) {
                box.style.display = "none";
                return;
            }
            tmr = setTimeout(function () {
                fetch("/contagem-tempo/api/busca-servidor?q=" + encodeURIComponent(q))
                    .then(function (r) {
                        return r.json();
                    })
                    .then(function (itens) {
                        box.innerHTML = "";
                        if (!itens.length) {
                            box.style.display = "none";
                            return;
                        }
                        itens.slice(0, 8).forEach(function (s) {
                            const a = document.createElement("button");
                            a.type = "button";
                            a.className = "list-group-item list-group-item-action";
                            a.textContent = s.nome + " — " + (s.cpf || s.id_servidor);
                            a.addEventListener("click", function () {
                                document.getElementById("ct-nome").value = s.nome || "";
                                document.getElementById("ct-cpf").value = s.cpf || "";
                                document.getElementById("ct-id-servidor").value =
                                    s.id_servidor || "";
                                document.getElementById("ct-nascimento").value = String(
                                    s.nascimento || ""
                                ).slice(0, 10);
                                document.getElementById("ct-unidade").value =
                                    s.unidade_atual || "";
                                const cargo = document.getElementById("ct-cargo");
                                if (s.cargo_funcao) {
                                    let found = false;
                                    for (let i = 0; i < cargo.options.length; i++) {
                                        if (cargo.options[i].value === s.cargo_funcao) {
                                            cargo.selectedIndex = i;
                                            found = true;
                                            break;
                                        }
                                    }
                                    if (!found) {
                                        const o = document.createElement("option");
                                        o.value = s.cargo_funcao;
                                        o.textContent = s.cargo_funcao;
                                        o.selected = true;
                                        cargo.appendChild(o);
                                    }
                                }
                                if (s.cat)
                                    document.getElementById("ct-cat").value = String(
                                        s.cat
                                    )
                                        .trim()
                                        .toUpperCase();
                                if (s.quadro) {
                                    const quadro = document.getElementById("ct-quadro");
                                    const valorQuadro = String(s.quadro)
                                        .trim()
                                        .toUpperCase();
                                    let encontrado = false;
                                    for (let i = 0; i < quadro.options.length; i++) {
                                        if (
                                            quadro.options[i].value.toUpperCase() ===
                                            valorQuadro
                                        ) {
                                            quadro.selectedIndex = i;
                                            encontrado = true;
                                            break;
                                        }
                                    }
                                    if (!encontrado) {
                                        const o = document.createElement("option");
                                        o.value = valorQuadro;
                                        o.textContent = valorQuadro;
                                        o.selected = true;
                                        quadro.appendChild(o);
                                    }
                                }
                                box.style.display = "none";
                                busca.value = "";
                            });
                            box.appendChild(a);
                        });
                        box.style.display = "block";
                    });
            }, 250);
        });
        document.addEventListener("click", function (e) {
            if (!box.contains(e.target) && e.target !== busca) box.style.display = "none";
        });
    }
})();
