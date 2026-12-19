"use strict";

const STARTING_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
const FILES = "abcdefgh";
const PIECES = {
  K: "♔",
  Q: "♕",
  R: "♖",
  B: "♗",
  N: "♘",
  P: "♙",
  k: "♚",
  q: "♛",
  r: "♜",
  b: "♝",
  n: "♞",
  p: "♟",
};
const PAGE_TITLES = {
  workspace: "Learning studio",
  "free-play": "Free play",
  puzzles: "Puzzle practice",
  sessions: "Saved sessions",
  settings: "Settings",
};
const PIECE_CHOICES = ["K", "Q", "R", "B", "N", "P", "k", "q", "r", "b", "n", "p"];
const boardDragListeners = new WeakMap();

const state = {
  session: null,
  selectedSquare: null,
  lastMove: null,
  highlights: { squares: [], moves: [], limit: 4 },
  editorPieces: null,
  editorSelection: "Q",
  variations: [],
  activeVariationId: null,
  puzzle: null,
  puzzleFilters: null,
  puzzleTags: { themes: [], openingTags: [] },
  puzzleCountTimer: null,
  puzzleCountGeneration: 0,
  puzzleLastMove: [],
  puzzleHintMove: [],
  puzzleOrientation: null,
  messages: [],
  tutorConversationOpen: false,
  account: null,
  authMode: "register",
  freePlayFen: STARTING_FEN,
  freePlayHistory: [],
  freePlaySelectedSquare: null,
  freePlayLastMove: [],
  freePlayStatus: { isCheck: false, isCheckmate: false, isStalemate: false },
  freePlayAnalysis: null,
  freePlayAnalysisTimer: null,
  freePlayAnalysisController: null,
  freePlayAnalysisGeneration: 0,
  learningAnalysis: null,
  learningAnalysisTimer: null,
  learningAnalysisController: null,
  learningAnalysisGeneration: 0,
  toastTimer: null,
};

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

function showToast(message, isError = false) {
  const toast = $("#toast");
  toast.textContent = message;
  toast.classList.toggle("is-error", isError);
  toast.classList.add("is-visible");
  window.clearTimeout(state.toastTimer);
  state.toastTimer = window.setTimeout(() => {
    toast.classList.remove("is-visible");
  }, 3600);
}

function boardStatusOptions(status, fen) {
  const parsed = parseFen(fen);
  return {
    kingSquare: status.is_check || status.is_checkmate
      ? findKingSquare(parsed.squares, parsed.turn)
      : null,
    kingStatus: status.is_checkmate ? "checkmate" : status.is_check ? "check" : null,
  };
}

function renderBoardStatus(labelSelector, indicatorSelector, status, fen) {
  const parsed = parseFen(fen);
  const sideToMove = parsed.turn === "w" ? "White" : "Black";
  const label = status.is_checkmate
    ? `Checkmate — ${sideToMove === "White" ? "Black" : "White"} wins`
    : status.is_stalemate
      ? "Stalemate — Draw"
      : status.is_check
        ? `${sideToMove} is in check`
        : `${sideToMove} to move`;
  $(labelSelector).textContent = label;
  $(indicatorSelector).textContent = status.is_checkmate ? "◆" : status.is_check ? "!" : parsed.turn === "w" ? "●" : "○";
  const container = $(labelSelector).closest(".board-status");
  container?.classList.toggle("is-check", status.is_check);
  container?.classList.toggle("is-checkmate", status.is_checkmate);
  container?.classList.toggle("is-stalemate", status.is_stalemate);
}

async function request(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: {
      ...(options.body ? { "Content-Type": "application/json" } : {}),
      ...options.headers,
    },
  });
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = body && body.detail;
    const message = Array.isArray(detail)
      ? detail.map((item) => item.msg || String(item)).join("; ")
      : detail || `Request failed (${response.status}).`;
    const error = new Error(message);
    error.status = response.status;
    if (response.status === 401 && !path.startsWith("/api/auth/")) {
      showAuth("login", "Your session has ended. Sign in again to continue.");
    }
    throw error;
  }
  return body;
}

function showAuth(mode = "register", message = "") {
  state.authMode = mode;
  $("#app-frame").hidden = true;
  $("#auth-screen").hidden = false;
  $("#auth-title").textContent = mode === "register" ? "Create your account" : "Welcome back";
  $("#auth-description").textContent = mode === "register"
    ? "Save your chess sessions and practice history to your local workspace."
    : "Sign in to continue learning in your private chess workspace.";
  $("#auth-submit").textContent = mode === "register" ? "Create account" : "Sign in";
  $("#auth-toggle").textContent = mode === "register"
    ? "Already have an account? Sign in"
    : "New to KnightNudge? Create an account";
  $("#auth-confirm-label").hidden = mode !== "register";
  $("#auth-confirm-password").hidden = mode !== "register";
  $("#auth-password").autocomplete = mode === "register" ? "new-password" : "current-password";
  $("#auth-confirm-password").value = "";
  $("#auth-message").textContent = message;
  $("#auth-message").hidden = !message;
}

async function startWorkspace(account) {
  state.account = account;
  $("#sidebar-username").textContent = account.username;
  $("#auth-screen").hidden = true;
  $("#app-frame").hidden = false;
  stopLearningAnalysis();
  state.learningAnalysis = null;
  $("#learning-evaluation").hidden = true;
  $("#toggle-learning-evaluation").textContent = "Show evaluation";
  $("#toggle-learning-evaluation").setAttribute("aria-expanded", "false");
  state.editorPieces = null;
  state.variations = [];
  state.activeVariationId = null;
  state.highlights = { squares: [], moves: [], limit: 4 };
  state.lastMove = [];
  await loadSession();
  const results = await Promise.allSettled([
    refreshPuzzleCount(currentPuzzleFilters()),
    loadPuzzleTags(),
    loadSettings(),
    refreshProfile(),
  ]);
  results.filter((result) => result.status === "rejected").forEach((result) => {
    showToast(result.reason.message || "A workspace panel could not be loaded.", true);
  });
}

async function submitAuth(event) {
  event.preventDefault();
  const password = $("#auth-password").value;
  if (
    state.authMode === "register"
    && password !== $("#auth-confirm-password").value
  ) {
    $("#auth-message").textContent = "The passwords do not match.";
    $("#auth-message").hidden = false;
    return;
  }
  const path = state.authMode === "register" ? "/api/auth/register" : "/api/auth/login";
  try {
    const account = await request(path, {
      method: "POST",
      body: JSON.stringify({
        username: $("#auth-username").value.trim(),
        password,
      }),
    });
    $("#auth-password").value = "";
    $("#auth-confirm-password").value = "";
    await startWorkspace(account);
  } catch (error) {
    $("#auth-message").textContent = error.message || "Sign-in could not be completed.";
    $("#auth-message").hidden = false;
  }
}

async function signOut() {
  window.clearTimeout(state.freePlayAnalysisTimer);
  state.freePlayAnalysisGeneration += 1;
  state.freePlayAnalysisController?.abort();
  state.freePlayAnalysisController = null;
  stopLearningAnalysis();
  await request("/api/auth/logout", { method: "POST" });
  state.account = null;
  state.session = null;
  $("#auth-form").reset();
  showAuth("login", "You have signed out.");
}

function withErrorToast(action) {
  return async (...args) => {
    try {
      return await action(...args);
    } catch (error) {
      showToast(error.message || "The request could not be completed.", true);
      return null;
    }
  };
}

function parseFen(fen) {
  const fields = fen.trim().split(/\s+/);
  if (fields.length < 4) {
    throw new Error("The position does not contain a complete FEN.");
  }
  const rows = fields[0].split("/");
  if (rows.length !== 8) {
    throw new Error("The FEN board must contain eight ranks.");
  }
  const squares = {};
  rows.forEach((row, rowIndex) => {
    let file = 0;
    for (const token of row) {
      if (/^[1-8]$/.test(token)) {
        file += Number(token);
      } else if (PIECES[token]) {
        if (file >= 8) throw new Error("The FEN rank is too wide.");
        const square = `${FILES[file]}${8 - rowIndex}`;
        squares[square] = token;
        file += 1;
      } else {
        throw new Error("The FEN contains an unknown piece or rank value.");
      }
    }
    if (file !== 8) throw new Error("Each FEN rank must describe eight squares.");
  });
  return {
    squares,
    turn: fields[1],
    castling: fields[2],
    enPassant: fields[3],
  };
}

function squareCoordinates(square, orientation = "w") {
  const file = FILES.indexOf(square[0]);
  const rank = Number(square[1]) - 1;
  const boardFile = orientation === "w" ? file : 7 - file;
  const boardRank = orientation === "w" ? 7 - rank : rank;
  return {
    x: 40 + boardFile * 75,
    y: 40 + boardRank * 75,
    centerX: 77.5 + boardFile * 75,
    centerY: 77.5 + boardRank * 75,
  };
}

function renderBoard(element, fen, options = {}) {
  if (!element) return;
  const previousListeners = boardDragListeners.get(element);
  if (previousListeners) {
    element.removeEventListener("click", previousListeners.click, true);
    element.removeEventListener("pointerdown", previousListeners.pointerdown);
    element.removeEventListener("pointermove", previousListeners.pointermove);
    element.removeEventListener("pointerup", previousListeners.pointerup);
    element.removeEventListener("pointercancel", previousListeners.pointercancel);
    boardDragListeners.delete(element);
  }
  let position;
  try {
    position = parseFen(fen);
  } catch (error) {
    element.innerHTML = "";
    showToast(error.message, true);
    return;
  }

  const orientation = options.orientation || "w";
  const selected = options.selected || null;
  const lastMove = options.lastMove || [];
  const highlightedSquares = new Set(options.highlights?.squares || []);
  const arrows = options.highlights?.moves || [];
  const interactive = Boolean(options.onSquare);
  const draggable = typeof options.onDrop === "function";
  let markup = [
    '<defs><marker id="arrow-head" markerWidth="10" markerHeight="10" refX="8" refY="5" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="#f0c95e"/></marker><marker id="engine-arrow-head-0" markerWidth="10" markerHeight="10" refX="8" refY="5" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="#e1ae48"/></marker><marker id="engine-arrow-head-1" markerWidth="10" markerHeight="10" refX="8" refY="5" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="#6c9d7d"/></marker><marker id="engine-arrow-head-2" markerWidth="10" markerHeight="10" refX="8" refY="5" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="#7894c1"/></marker></defs>',
    '<rect class="board-background" x="0" y="0" width="680" height="680" rx="4"/>',
  ];

  for (let rank = 0; rank < 8; rank += 1) {
    for (let file = 0; file < 8; file += 1) {
      const boardFile = orientation === "w" ? file : 7 - file;
      const boardRank = orientation === "w" ? rank : 7 - rank;
      const square = `${FILES[boardFile]}${8 - boardRank}`;
      const x = 40 + file * 75;
      const y = 40 + rank * 75;
      const isLight = (file + rank) % 2 === 0;
      const isSelected = selected === square;
      const isLast = lastMove.includes(square);
      const isHighlighted = highlightedSquares.has(square);
      const piece = position.squares[square];
      const isKingStatusSquare = options.kingSquare === square;
      const label = `${square}${piece ? `, ${pieceName(piece)}` : ""}`;
      const classes = [
        "square",
        isLight ? "square-light" : "square-dark",
        interactive ? "" : "square-disabled",
        isSelected ? "square-selected" : "",
        isLast ? "square-last" : "",
        isHighlighted ? "square-highlight" : "",
        isKingStatusSquare ? `square-${options.kingStatus}` : "",
        draggable && piece ? "square-draggable" : "",
      ].filter(Boolean).join(" ");
      markup.push(
        `<g class="${classes}" data-square="${square}" data-piece="${piece || ""}" role="${interactive ? "button" : "img"}" tabindex="${interactive ? "0" : "-1"}" aria-disabled="${!interactive}" aria-label="${label}" aria-pressed="${isSelected}">`,
        `<rect class="square-base" x="${x}" y="${y}" width="75" height="75"/>`,
        `<rect class="square-focus" x="${x + 2}" y="${y + 2}" width="71" height="71" rx="3"/>`,
      );
      if (piece) {
        const color = piece === piece.toUpperCase() ? "piece-white" : "piece-black";
        const centerX = x + 37.5;
        const centerY = y + 39;
        markup.push(
          `<text class="chess-piece ${color}" x="${centerX}" y="${centerY}" aria-hidden="true">${PIECES[piece]}</text>`,
        );
      }
      markup.push("</g>");
    }
  }

  for (let index = 0; index < 8; index += 1) {
    const file = orientation === "w" ? FILES[index] : FILES[7 - index];
    const rank = orientation === "w" ? 8 - index : index + 1;
    const bottomSquare = `${file}${orientation === "w" ? 1 : 8}`;
    const leftSquare = `${orientation === "w" ? "a" : "h"}${rank}`;
    const bottom = squareCoordinates(bottomSquare, orientation);
    const left = squareCoordinates(leftSquare, orientation);
    markup.push(
      `<text class="board-coordinate ${isLightSquare(bottomSquare) ? "" : "board-coordinate-light"}" x="${bottom.centerX}" y="652">${file}</text>`,
      `<text class="board-coordinate ${isLightSquare(leftSquare) ? "" : "board-coordinate-light"}" x="23" y="${left.centerY}">${rank}</text>`,
    );
  }

  arrows.slice(0, options.highlights?.limit || 4).forEach((uci) => {
    const from = squareCoordinates(uci.slice(0, 2), orientation);
    const to = squareCoordinates(uci.slice(2, 4), orientation);
    markup.push(
      `<line class="move-arrow" x1="${from.centerX}" y1="${from.centerY}" x2="${to.centerX}" y2="${to.centerY}" marker-end="url(#arrow-head)"/>`,
    );
  });

  element.innerHTML = markup.join("");
  if (options.onSquare) {
    $$("[data-square]", element).forEach((squareElement) => {
      const activate = () => options.onSquare(squareElement.dataset.square);
      if (!draggable) squareElement.addEventListener("click", activate);
      squareElement.addEventListener("keydown", (event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          activate();
        }
      });
    });
  }
  if (draggable) {
    let drag = null;
    let suppressClick = false;
    let dragGhost = null;
    const click = (event) => {
      if (suppressClick) {
        suppressClick = false;
        event.preventDefault();
        event.stopImmediatePropagation();
        return;
      }
      const squareElement = event.target instanceof Element
        ? event.target.closest("[data-square]")
        : null;
      const square = squareElement?.dataset.square || squareFromPointer(element, event, orientation);
      if (square) options.onSquare(square);
    };
    const pointerdown = (event) => {
      const squareElement = event.target instanceof Element
        ? event.target.closest("[data-square]")
        : null;
      if (!squareElement?.dataset.piece) return;
      drag = {
        pointerId: event.pointerId,
        from: squareElement.dataset.square,
        piece: squareElement.dataset.piece,
        startX: event.clientX,
        startY: event.clientY,
        moved: false,
        squareElement,
      };
      element.setPointerCapture(event.pointerId);
    };
    const pointermove = (event) => {
      if (!drag || drag.pointerId !== event.pointerId) return;
      if (!drag.moved && Math.hypot(event.clientX - drag.startX, event.clientY - drag.startY) < 5) return;
      drag.moved = true;
      event.preventDefault();
      drag.squareElement.classList.add("square-dragging");
      if (!dragGhost) {
        dragGhost = document.createElementNS("http://www.w3.org/2000/svg", "text");
        dragGhost.setAttribute(
          "class",
          `chess-piece drag-ghost ${drag.piece === drag.piece.toUpperCase() ? "piece-white" : "piece-black"}`,
        );
        dragGhost.textContent = PIECES[drag.piece];
        element.appendChild(dragGhost);
      }
      const point = pointerSvgPoint(element, event);
      dragGhost.setAttribute("x", point.x);
      dragGhost.setAttribute("y", point.y);
    };
    const finishDrag = (event, cancelled = false) => {
      if (!drag || drag.pointerId !== event.pointerId) return;
      const completedDrag = drag;
      drag = null;
      completedDrag.squareElement.classList.remove("square-dragging");
      dragGhost?.remove();
      dragGhost = null;
      if (!completedDrag.moved || cancelled) return;
      suppressClick = true;
      window.setTimeout(() => {
        suppressClick = false;
      }, 0);
      const destination = squareFromPointer(element, event, orientation);
      if (destination && destination !== completedDrag.from) {
        const result = options.onDrop(completedDrag.from, destination);
        if (result && typeof result.catch === "function") {
          result.catch((error) => showToast(error.message || "That move could not be played.", true));
        }
      }
    };
    const pointerup = (event) => finishDrag(event);
    const pointercancel = (event) => finishDrag(event, true);
    element.addEventListener("click", click, true);
    element.addEventListener("pointerdown", pointerdown);
    element.addEventListener("pointermove", pointermove);
    element.addEventListener("pointerup", pointerup);
    element.addEventListener("pointercancel", pointercancel);
    boardDragListeners.set(element, { click, pointerdown, pointermove, pointerup, pointercancel });
  }
}

function pointerSvgPoint(element, event) {
  const point = element.createSVGPoint();
  point.x = event.clientX;
  point.y = event.clientY;
  return point.matrixTransform(element.getScreenCTM().inverse());
}

function squareFromPointer(element, event, orientation) {
  const point = pointerSvgPoint(element, event);
  const file = Math.floor((point.x - 40) / 75);
  const rank = Math.floor((point.y - 40) / 75);
  if (file < 0 || file > 7 || rank < 0 || rank > 7) return null;
  const boardFile = orientation === "w" ? file : 7 - file;
  const boardRank = orientation === "w" ? 7 - rank : rank;
  return `${FILES[boardFile]}${boardRank + 1}`;
}

function renderFreePlay() {
  const status = state.freePlayStatus;
  $("#free-play-fen").value = state.freePlayFen;
  renderBoardStatus(
    "#free-play-turn-label",
    "#free-play-turn-indicator",
    {
      is_check: status.isCheck,
      is_checkmate: status.isCheckmate,
      is_stalemate: status.isStalemate,
    },
    state.freePlayFen,
  );
  $("#free-play-move-count").textContent = `${state.freePlayHistory.length} move${state.freePlayHistory.length === 1 ? "" : "s"}`;
  $("#free-play-moves").innerHTML = formatMoves(
    state.freePlayHistory.map((entry) => entry.san),
  );
  renderBoard($("#free-play-board"), state.freePlayFen, {
    selected: state.freePlaySelectedSquare,
    lastMove: state.freePlayLastMove,
    ...boardStatusOptions({
      is_check: status.isCheck,
      is_checkmate: status.isCheckmate,
      is_stalemate: status.isStalemate,
    }, state.freePlayFen),
    onSquare: handleFreePlaySquare,
    onDrop: handleFreePlayDrop,
  });
  renderFreePlayEvaluation();
  renderFreePlayEngineArrows();
}

function findKingSquare(squares, turn) {
  const king = turn === "w" ? "K" : "k";
  return Object.keys(squares).find((square) => squares[square] === king) || null;
}

function renderFreePlayEvaluation() {
  renderEvaluationPanel("free-play", state.freePlayAnalysis, "Waiting for the first engine line.");
}

function renderLearningEvaluation() {
  const emptyText = isLearningEvaluationVisible()
    ? "Waiting for the first engine line."
    : "Show evaluation to request an engine review.";
  renderEvaluationPanel("learning", state.learningAnalysis, emptyText);
  const moves = state.session?.moves_uci || [];
  $("#learning-move-count").textContent = `${moves.length} move${moves.length === 1 ? "" : "s"}`;
  $("#learning-moves").innerHTML = moves.length
    ? formatMoves(moves)
    : '<span class="empty-note">Moves played in this session appear here.</span>';
  renderLearningEngineArrow();
}

function renderEvaluationPanel(prefix, evaluation, emptyText) {
  const scoreElement = $(`#${prefix}-eval-score`);
  const barElement = $(`#${prefix}-eval-bar`);
  const linesElement = $(`#${prefix}-engine-lines`);
  if (!evaluation) {
    scoreElement.textContent = "—";
    barElement.style.width = "50%";
    $(`#${prefix}-depth`).textContent = "—";
    linesElement.innerHTML = `<span class="empty-note">${escapeHtml(emptyText)}</span>`;
    return;
  }
  scoreElement.textContent = engineScore(evaluation);
  if (evaluation.mate_in !== null) {
    barElement.style.width = evaluation.mate_in > 0 ? "97%" : "3%";
  } else if (evaluation.centipawns_white !== null) {
    const pawns = evaluation.centipawns_white / 100;
    barElement.style.width = `${Math.max(3, Math.min(97, 50 + pawns * 8))}%`;
  } else barElement.style.width = "50%";
  $(`#${prefix}-depth`).textContent = evaluation.depth ?? "—";
  linesElement.innerHTML = (evaluation.lines || []).map((line, index) => {
    const variation = (line.moves_san || []).slice(0, 8).join(" ");
    return `<div class="engine-line"><span class="engine-line-marker engine-line-marker-${index}">${index + 1}</span><strong>${escapeHtml(engineScore(line))}</strong><span class="engine-line-moves" title="${escapeHtml(variation)}">${escapeHtml(variation || "No continuation")}</span></div>`;
  }).join("") || '<span class="empty-note">No engine continuation is available.</span>';
}

function engineScore(line) {
  if (line.mate_in !== null) {
    return line.mate_in > 0 ? `M${line.mate_in}` : `−M${Math.abs(line.mate_in)}`;
  }
  if (line.centipawns_white !== null) {
    const pawns = line.centipawns_white / 100;
    return `${pawns > 0 ? "+" : ""}${pawns.toFixed(2)}`;
  }
  return "—";
}

function renderFreePlayEngineArrows() {
  const board = $("#free-play-board");
  board.querySelector(".free-play-engine-arrows")?.remove();
  const lines = state.freePlayAnalysis?.lines || [];
  if (!lines.length) return;
  const layer = document.createElementNS("http://www.w3.org/2000/svg", "g");
  layer.setAttribute("class", "free-play-engine-arrows");
  lines.slice(0, 3).forEach((line, index) => {
    if (!line.best_move_uci) return;
    const from = squareCoordinates(line.best_move_uci.slice(0, 2));
    const to = squareCoordinates(line.best_move_uci.slice(2, 4));
    const arrow = document.createElementNS("http://www.w3.org/2000/svg", "line");
    arrow.setAttribute("class", `move-arrow engine-line-arrow engine-line-arrow-${index}`);
    arrow.setAttribute("x1", from.centerX);
    arrow.setAttribute("y1", from.centerY);
    arrow.setAttribute("x2", to.centerX);
    arrow.setAttribute("y2", to.centerY);
    arrow.setAttribute("marker-end", `url(#engine-arrow-head-${index})`);
    layer.appendChild(arrow);
  });
  board.appendChild(layer);
}

function renderLearningEngineArrow() {
  const board = $("#main-board");
  board.querySelector(".learning-engine-arrow")?.remove();
  const move = isLearningEvaluationVisible()
    ? state.learningAnalysis?.lines?.[0]?.best_move_uci
    : null;
  if (!move) return;
  const from = squareCoordinates(move.slice(0, 2));
  const to = squareCoordinates(move.slice(2, 4));
  const layer = document.createElementNS("http://www.w3.org/2000/svg", "g");
  layer.setAttribute("class", "learning-engine-arrow");
  const arrow = document.createElementNS("http://www.w3.org/2000/svg", "line");
  arrow.setAttribute("class", "move-arrow engine-line-arrow engine-line-arrow-0");
  arrow.setAttribute("x1", from.centerX);
  arrow.setAttribute("y1", from.centerY);
  arrow.setAttribute("x2", to.centerX);
  arrow.setAttribute("y2", to.centerY);
  arrow.setAttribute("marker-end", "url(#engine-arrow-head-0)");
  layer.appendChild(arrow);
  board.appendChild(layer);
}

function isFreePlayVisible() {
  return !$("#app-frame").hidden && $("#page-free-play").classList.contains("is-active");
}

function queueFreePlayAnalysis(delay = 250, preserveAnalysis = false) {
  window.clearTimeout(state.freePlayAnalysisTimer);
  state.freePlayAnalysisGeneration += 1;
  state.freePlayAnalysisController?.abort();
  state.freePlayAnalysisController = null;
  if (!preserveAnalysis) state.freePlayAnalysis = null;
  $("#free-play-eval-status").textContent = "Connecting to Stockfish…";
  renderFreePlayEvaluation();
  renderFreePlayEngineArrows();
  if (!isFreePlayVisible()) return;
  const generation = state.freePlayAnalysisGeneration;
  state.freePlayAnalysisTimer = window.setTimeout(
    () => streamFreePlayAnalysis(generation),
    delay,
  );
}

function isLearningEvaluationVisible() {
  return !$("#app-frame").hidden
    && $("#page-workspace").classList.contains("is-active")
    && !$("#learning-evaluation").hidden;
}

function stopLearningAnalysis() {
  window.clearTimeout(state.learningAnalysisTimer);
  state.learningAnalysisGeneration += 1;
  state.learningAnalysisController?.abort();
  state.learningAnalysisController = null;
}

function queueLearningAnalysis(delay = 250, preserveAnalysis = false) {
  stopLearningAnalysis();
  if (!preserveAnalysis) state.learningAnalysis = null;
  $("#learning-eval-status").textContent = "Connecting to Stockfish…";
  renderLearningEvaluation();
  if (!isLearningEvaluationVisible() || !state.session) return;
  const generation = state.learningAnalysisGeneration;
  state.learningAnalysisTimer = window.setTimeout(
    () => streamLearningAnalysis(generation),
    delay,
  );
}

async function streamLearningAnalysis(generation) {
  if (generation !== state.learningAnalysisGeneration || !isLearningEvaluationVisible()) return;
  const fen = state.session.fen;
  const controller = new AbortController();
  state.learningAnalysisController = controller;
  $("#learning-eval-status").textContent = "Analyzing position…";
  let restart = true;
  window.clearTimeout(state.learningAnalysisTimer);
  try {
    await consumeAnalysisStream(
      fen,
      controller,
      () => generation === state.learningAnalysisGeneration
        && fen === state.session?.fen
        && isLearningEvaluationVisible(),
      (result) => {
        state.learningAnalysis = result;
        $("#learning-eval-status").textContent = `Stockfish · depth ${result.depth ?? "…"}`;
        renderLearningEvaluation();
      },
    );
  } catch (error) {
    if (error.name === "AbortError" || generation !== state.learningAnalysisGeneration) {
      restart = false;
    } else if (error.status || error.name === "SyntaxError") {
      restart = false;
      $("#learning-eval-status").textContent = error.status === 503
        ? "Stockfish unavailable"
        : "Evaluation failed";
      $("#learning-eval-status").textContent += ". Check the engine setup and try again.";
    } else {
      $("#learning-eval-status").textContent = "Reconnecting to Stockfish…";
    }
  } finally {
    if (state.learningAnalysisController === controller) {
      state.learningAnalysisController = null;
    }
    if (
      restart
      && generation === state.learningAnalysisGeneration
      && fen === state.session?.fen
      && isLearningEvaluationVisible()
    ) {
      queueLearningAnalysis(350, true);
    }
  }
}

async function streamFreePlayAnalysis(generation) {
  if (generation !== state.freePlayAnalysisGeneration || !isFreePlayVisible()) return;
  const fen = state.freePlayFen;
  const controller = new AbortController();
  state.freePlayAnalysisController = controller;
  $("#free-play-eval-status").textContent = "Analyzing position…";
  let restart = true;
  window.clearTimeout(state.freePlayAnalysisTimer);
  try {
    await consumeAnalysisStream(
      fen,
      controller,
      () => generation === state.freePlayAnalysisGeneration
        && fen === state.freePlayFen
        && isFreePlayVisible(),
      (result) => {
        state.freePlayAnalysis = result;
        $("#free-play-eval-status").textContent = `Stockfish · depth ${result.depth ?? "…"}`;
        renderFreePlayEvaluation();
        renderFreePlayEngineArrows();
      },
    );
  } catch (error) {
    if (error.name === "AbortError" || generation !== state.freePlayAnalysisGeneration) {
      restart = false;
    } else if (error.status || error.name === "SyntaxError") {
      restart = false;
      $("#free-play-eval-status").textContent = error.status === 503
        ? "Stockfish unavailable"
        : "Evaluation failed";
      $("#free-play-eval-status").textContent += ". Check the engine setup and try again.";
    } else {
      $("#free-play-eval-status").textContent = "Reconnecting to Stockfish…";
    }
  } finally {
    if (state.freePlayAnalysisController === controller) {
      state.freePlayAnalysisController = null;
    }
    if (
      restart
      && generation === state.freePlayAnalysisGeneration
      && fen === state.freePlayFen
      && isFreePlayVisible()
    ) {
      queueFreePlayAnalysis(350, true);
    }
  }
}

async function consumeAnalysisStream(fen, controller, isCurrent, onResult) {
  const response = await fetch("/api/analysis/stream", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ fen, multipv: 3 }),
    signal: controller.signal,
  });
  if (!response.ok) {
    const payload = await response.json();
    const error = new Error(payload.detail || "Stockfish analysis failed.");
    error.status = response.status;
    throw error;
  }
  if (!response.body) throw new Error("The browser could not open the analysis stream.");
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { value, done } = await reader.read();
    if (done) return;
    buffer += decoder.decode(value, { stream: true });
    let boundary = buffer.indexOf("\n\n");
    while (boundary !== -1) {
      const event = buffer.slice(0, boundary);
      buffer = buffer.slice(boundary + 2);
      const data = event.split("\n")
        .filter((line) => line.startsWith("data:"))
        .map((line) => line.slice(5).trim())
        .join("\n");
      if (data) {
        const result = JSON.parse(data);
        if (result.error) {
          const error = new Error(result.error);
          error.status = result.status;
          throw error;
        }
        if (!isCurrent()) return;
        onResult(result);
      }
      boundary = buffer.indexOf("\n\n");
    }
  }
}

async function submitFreePlayMove(uci) {
  const result = await request("/api/free-play/moves", {
    method: "POST",
    body: JSON.stringify({ fen: state.freePlayFen, uci }),
  });
  state.freePlayHistory.push({
    fen: state.freePlayFen,
    move_uci: result.move_uci,
    san: result.move_san,
    status: state.freePlayStatus,
  });
  state.freePlayFen = result.fen;
  state.freePlayLastMove = [result.move_uci.slice(0, 2), result.move_uci.slice(2, 4)];
  state.freePlayStatus = {
    isCheck: result.is_check,
    isCheckmate: result.is_checkmate,
    isStalemate: result.is_stalemate,
  };
  state.freePlaySelectedSquare = null;
  renderFreePlay();
  queueFreePlayAnalysis();
}

async function handleFreePlayDrop(from, to) {
  const uci = parseUciInput(
    `${from}${to}`,
    $("#free-play-promotion").value,
    state.freePlayFen,
  );
  state.freePlaySelectedSquare = null;
  try {
    await submitFreePlayMove(uci);
  } catch (error) {
    showToast(error.message || "That move is not legal.", true);
    renderFreePlay();
  }
}

async function handleFreePlaySquare(square) {
  const parsed = parseFen(state.freePlayFen);
  const piece = parsed.squares[square];
  const isSideToMovePiece = piece && (
    parsed.turn === "w" ? piece === piece.toUpperCase() : piece === piece.toLowerCase()
  );
  if (!state.freePlaySelectedSquare || isSideToMovePiece) {
    state.freePlaySelectedSquare = isSideToMovePiece ? square : null;
    renderFreePlay();
    return;
  }
  const uci = parseUciInput(
    `${state.freePlaySelectedSquare}${square}`,
    $("#free-play-promotion").value,
    state.freePlayFen,
  );
  try {
    await submitFreePlayMove(uci);
  } catch (error) {
    showToast(error.message || "That move is not legal.", true);
    state.freePlaySelectedSquare = null;
    renderFreePlay();
  }
}

function pieceName(piece) {
  const names = { K: "white king", Q: "white queen", R: "white rook", B: "white bishop", N: "white knight", P: "white pawn", k: "black king", q: "black queen", r: "black rook", b: "black bishop", n: "black knight", p: "black pawn" };
  return names[piece] || "piece";
}

function isLightSquare(square) {
  const file = FILES.indexOf(square[0]);
  const rank = Number(square[1]) - 1;
  return (file + rank) % 2 === 1;
}

function formatMoves(moves) {
  if (!moves || moves.length === 0) return '<span class="empty-note">Your moves will appear here.</span>';
  return moves.map((move, index) => {
    const number = Math.floor(index / 2) + 1;
    return `<span class="move-chip">${number}${index % 2 ? "..." : "."} ${escapeHtml(move)}</span>`;
  }).join("");
}

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (character) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  })[character]);
}

function renderSession() {
  const session = state.session;
  if (!session) return;
  $("#fen-input").value = session.fen;
  renderBoardStatus("#turn-label", "#turn-indicator", session, session.fen);
  $("#move-count").textContent = session.moves_uci.length;
  $("#move-list").innerHTML = formatMoves(session.moves_uci);
  const disabled = session.board_mode === "tutor_controlled" || session.status !== "active";
  [
    "promotion-piece",
    "load-fen",
    "undo-main",
    "reset-main",
    "toggle-editor",
    "editor-clear",
    "editor-clear-board",
    "editor-reset-board",
    "apply-editor",
  ].forEach((id) => {
    const control = document.getElementById(id);
    if (control) control.disabled = disabled;
  });
  state.selectedSquare = null;
  const canInteract = !disabled && !state.editorPieces;
  renderBoard($("#main-board"), session.fen, {
    selected: state.selectedSquare,
    lastMove: state.lastMove || [],
    highlights: state.highlights,
    ...boardStatusOptions(session, session.fen),
    onSquare: canInteract || state.editorPieces ? (square) => handleMainSquare(square) : null,
    onDrop: canInteract && !state.editorPieces ? handleMainDrop : null,
  });
  renderLearningEngineArrow();
  renderLearningEvaluation();
  if (isLearningEvaluationVisible()) queueLearningAnalysis();
}

function refreshMainBoard() {
  if (!state.session) return;
  const fen = state.editorPieces ? editorFenPreview() : state.session.fen;
  const canInteract = state.session.board_mode !== "tutor_controlled" && state.session.status === "active";
  renderBoard($("#main-board"), fen, {
    selected: state.selectedSquare,
    lastMove: state.lastMove || [],
    highlights: state.highlights,
    onSquare: canInteract ? (square) => handleMainSquare(square) : null,
    onDrop: canInteract && !state.editorPieces ? handleMainDrop : null,
  });
  renderLearningEngineArrow();
}

async function loadSession(sessionId) {
  state.session = await request(sessionId ? `/api/sessions/${sessionId}` : "/api/sessions/active");
  state.lastMove = state.session.moves_uci.slice(-1).map((move) => [move.slice(0, 2), move.slice(2, 4)]).flat();
  const [highlights, messages] = await Promise.all([
    request(`/api/sessions/${state.session.session_id}/highlights`),
    request(`/api/sessions/${state.session.session_id}/messages`),
  ]);
  state.highlights = highlights;
  state.messages = messages;
  state.tutorConversationOpen = messages.length > 0;
  renderSession();
  renderConversation();
  await loadVariations();
}

function parseUciInput(input, promotion, fen = state.session?.fen) {
  const move = input.trim().toLowerCase();
  if (/^[a-h][1-8][a-h][1-8]$/.test(move)) {
    const piece = fen ? parseFen(fen).squares[move.slice(0, 2)] : null;
    const reachesBackRank = move[3] === "1" || move[3] === "8";
    const isPawn = piece === "P" || piece === "p";
    return isPawn && reachesBackRank ? `${move}${promotion || "q"}` : move;
  }
  if (/^[a-h][1-8][a-h][1-8][qrbn]$/.test(move)) return move;
  throw new Error("Choose a piece and destination square.");
}

async function submitMainMove(uci) {
  const result = await request(`/api/sessions/${state.session.session_id}/moves`, {
    method: "POST",
    body: JSON.stringify({ uci }),
  });
  state.session = result;
  state.lastMove = [uci.slice(0, 2), uci.slice(2, 4)];
  renderSession();
}

async function handleMainSquare(square) {
  if ($("#editor-panel").hidden === false && state.editorPieces) {
    const existingPiece = state.editorPieces[square];
    const pieceChanged = state.editorSelection === "erase"
      ? Boolean(existingPiece)
      : existingPiece !== state.editorSelection;
    if (pieceChanged) {
      if (existingPiece) clearEditorCastlingRights(square, existingPiece);
      if (state.editorSelection === "erase") delete state.editorPieces[square];
      else state.editorPieces[square] = state.editorSelection;
      $("#editor-ep").value = "";
    }
    state.selectedSquare = square;
    refreshMainBoard();
    return;
  }
  if (!state.selectedSquare) {
    state.selectedSquare = square;
    refreshMainBoard();
    return;
  }
  if (state.selectedSquare === square) {
    state.selectedSquare = null;
    refreshMainBoard();
    return;
  }
  const uci = parseUciInput(
    `${state.selectedSquare}${square}`,
    $("#promotion-piece").value,
    state.session.fen,
  );
  state.selectedSquare = null;
  try {
    await submitMainMove(uci);
  } catch (error) {
    showToast(error.message || "That move could not be played.", true);
    refreshMainBoard();
  }
}

function handleMainDrop(from, to) {
  state.selectedSquare = from;
  return handleMainSquare(to);
}

function showPage(name) {
  const wasFreePlayVisible = $("#page-free-play").classList.contains("is-active");
  if (wasFreePlayVisible && name !== "free-play") {
    window.clearTimeout(state.freePlayAnalysisTimer);
    state.freePlayAnalysisGeneration += 1;
    state.freePlayAnalysisController?.abort();
    state.freePlayAnalysisController = null;
  }
  const wasLearningEvaluationVisible = isLearningEvaluationVisible();
  if (wasLearningEvaluationVisible && name !== "workspace") {
    stopLearningAnalysis();
  }
  $$(".nav-link[data-page]").forEach((button) => {
    button.classList.toggle("is-active", button.dataset.page === name);
  });
  $$(".page").forEach((page) => {
    page.classList.toggle("is-active", page.id === `page-${name}`);
  });
  $("#current-page-title").textContent = PAGE_TITLES[name] || PAGE_TITLES.workspace;
  if (name === "sessions") withErrorToast(refreshActivity)();
  if (name === "settings") withErrorToast(refreshProfile)();
  if (name === "puzzles") withErrorToast(refreshPuzzleCount)();
  if (name === "free-play") {
    renderFreePlay();
    if (!state.freePlayAnalysisController) queueFreePlayAnalysis();
  }
  if (name === "workspace" && !$("#learning-evaluation").hidden) {
    queueLearningAnalysis();
  }
}

function editorFenPreview() {
  if (!state.editorPieces) return state.session.fen;
  const ranks = [];
  for (let rank = 8; rank >= 1; rank -= 1) {
    let row = "";
    let empty = 0;
    for (const file of FILES) {
      const piece = state.editorPieces[`${file}${rank}`];
      if (piece) {
        if (empty) row += empty;
        row += piece;
        empty = 0;
      } else {
        empty += 1;
      }
    }
    if (empty) row += empty;
    ranks.push(row);
  }
  return `${ranks.join("/")} ${$("#editor-turn").value} ${$("#editor-castling").value.trim() || "-"} ${$("#editor-ep").value.trim() || "-"} 0 1`;
}

function initializeEditor() {
  loadEditorPosition(state.session.fen);
  state.editorSelection = "Q";
  $("#editor-panel").hidden = false;
  renderPalette();
  refreshMainBoard();
}

function loadEditorPosition(fen) {
  const position = parseFen(fen);
  state.editorPieces = { ...position.squares };
  $("#editor-turn").value = position.turn;
  $("#editor-castling").value = position.castling === "-" ? "" : position.castling;
  $("#editor-ep").value = position.enPassant === "-" ? "" : position.enPassant;
  state.selectedSquare = null;
}

function clearEditorCastlingRights(square, piece) {
  const rightsToRemove = new Set();
  if (piece === "K" && square === "e1") {
    ["K", "Q"].forEach((right) => rightsToRemove.add(right));
  }
  if (piece === "k" && square === "e8") {
    ["k", "q"].forEach((right) => rightsToRemove.add(right));
  }
  if (piece === "R" && square === "h1") rightsToRemove.add("K");
  if (piece === "R" && square === "a1") rightsToRemove.add("Q");
  if (piece === "r" && square === "h8") rightsToRemove.add("k");
  if (piece === "r" && square === "a8") rightsToRemove.add("q");
  $("#editor-castling").value = $("#editor-castling").value
    .split("")
    .filter((right) => !rightsToRemove.has(right))
    .join("");
}

function renderPalette() {
  const palette = $("#piece-palette");
  palette.innerHTML = PIECE_CHOICES.map((piece) => {
    const selected = state.editorSelection === piece ? " is-selected" : "";
    return `<button type="button" class="palette-piece${selected}" data-piece="${piece}" aria-label="Select ${pieceName(piece)}">${PIECES[piece]}</button>`;
  }).join("") + `<button type="button" class="palette-piece erase-piece${state.editorSelection === "erase" ? " is-selected" : ""}" data-piece="erase" aria-label="Erase a piece">⌫</button>`;
  $$("[data-piece]", palette).forEach((button) => {
    button.addEventListener("click", () => {
      state.editorSelection = button.dataset.piece;
      renderPalette();
    });
  });
}

async function applyEditor() {
  const fen = editorFenPreview();
  state.session = await request(`/api/sessions/${state.session.session_id}/position`, {
    method: "PUT",
    body: JSON.stringify({ fen }),
  });
  state.editorPieces = null;
  $("#editor-panel").hidden = true;
  state.lastMove = [];
  renderSession();
  showToast("Position validated and loaded.");
}

async function loadFenInput() {
  state.session = await request(`/api/sessions/${state.session.session_id}/position`, {
    method: "PUT",
    body: JSON.stringify({ fen: $("#fen-input").value }),
  });
  state.editorPieces = null;
  state.lastMove = [];
  renderSession();
  showToast("Position loaded and saved.");
}

async function loadVariations() {
  state.variations = await request(`/api/sessions/${state.session.session_id}/variations`);
  if (!state.variations.some((variation) => variation.variation_id === state.activeVariationId)) {
    state.activeVariationId = state.variations[0]?.variation_id || null;
  }
  renderVariations();
}

function renderVariations() {
  const empty = $("#variation-empty");
  const workspace = $("#variation-workspace");
  const variation = state.variations.find((item) => item.variation_id === state.activeVariationId);
  empty.hidden = Boolean(variation);
  workspace.hidden = !variation;
  if (!variation) return;
  const select = $("#variation-select");
  select.innerHTML = state.variations.map((item) =>
    `<option value="${escapeHtml(item.variation_id)}"${item.variation_id === variation.variation_id ? " selected" : ""}>${escapeHtml(item.name)}</option>`,
  ).join("");
  $("#variation-moves").textContent = variation.moves_uci.join(" · ") || "No moves in this line yet.";
  renderBoard($("#variation-board"), variation.fen, {
    onSquare: (square) => handleVariationSquare(square),
    onDrop: (from, to) => handleVariationDrop(from, to),
    selected: state.variationSelection || null,
    lastMove: variation.moves_uci.slice(-1).map((move) => [move.slice(0, 2), move.slice(2, 4)]).flat(),
    ...boardStatusOptions(variation, variation.fen),
  });
  renderBoardStatus("#variation-turn-label", "#variation-turn-indicator", variation, variation.fen);
}

async function handleVariationSquare(square) {
  if (!state.variationSelection) {
    state.variationSelection = square;
    renderVariations();
    return;
  }
  const from = state.variationSelection;
  state.variationSelection = null;
  const variation = state.variations.find((item) => item.variation_id === state.activeVariationId);
  if (!variation) return;
  try {
    await playVariationMove(parseUciInput(`${from}${square}`, null, variation.fen));
  } catch (error) {
    showToast(error.message || "That variation move could not be played.", true);
    renderVariations();
  }
}

function handleVariationDrop(from, to) {
  state.variationSelection = from;
  return handleVariationSquare(to);
}

async function playVariationMove(uci) {
  const variation = state.variations.find((item) => item.variation_id === state.activeVariationId);
  if (!variation) return;
  const updated = await request(
    `/api/sessions/${state.session.session_id}/variations/${variation.variation_id}/moves`,
    { method: "POST", body: JSON.stringify({ uci }) },
  );
  state.variations = state.variations.map((item) =>
    item.variation_id === updated.variation_id ? updated : item,
  );
  state.variationSelection = null;
  renderVariations();
}

async function refreshPuzzleCount(
  params = state.puzzleFilters || currentPuzzleFilters(),
) {
  const generation = ++state.puzzleCountGeneration;
  const query = params.toString();
  const result = await request(`/api/puzzles/count${query ? `?${query}` : ""}`);
  if (generation !== state.puzzleCountGeneration) return result.count;
  $("#puzzle-match-count").textContent = `${result.count.toLocaleString()} matching puzzles`;
  $("#puzzle-count").textContent = result.count.toLocaleString();
  $("#puzzle-count-nav").textContent = result.count > 999 ? "999+" : result.count;
  const hasPuzzles = result.count > 0;
  $("#puzzle-empty-title").textContent = hasPuzzles
    ? "Choose a puzzle"
    : query ? "No matching puzzles" : "No puzzles available";
  $("#puzzle-empty-copy").textContent = hasPuzzles
    ? "Adjust the filters, then load a puzzle."
    : query
      ? "Try a wider rating range or remove a tag filter."
      : "Import your Lichess puzzle CSV to start practicing.";
  return result.count;
}

function currentPuzzleFilters() {
  const params = new URLSearchParams();
  const minimum = $("#filter-min-rating").value;
  const maximum = $("#filter-max-rating").value;
  const theme = $("#filter-theme").value.trim();
  const opening = $("#filter-opening").value.trim();
  if (minimum) params.set("minimum_rating", minimum);
  if (maximum) params.set("maximum_rating", maximum);
  if (theme) params.set("theme", theme);
  if (opening) params.set("opening_tag", opening);
  return params;
}

function schedulePuzzleCountRefresh() {
  state.puzzleFilters = currentPuzzleFilters();
  window.clearTimeout(state.puzzleCountTimer);
  state.puzzleCountTimer = window.setTimeout(
    withErrorToast(() => refreshPuzzleCount(state.puzzleFilters)),
    180,
  );
}

async function loadPuzzleTags() {
  const tags = await request("/api/puzzles/tags");
  state.puzzleTags = {
    themes: tags.themes,
    openingTags: tags.opening_tags,
  };
  populatePuzzleTagSelect("theme");
  populatePuzzleTagSelect("opening");
}

function populatePuzzleTagSelect(kind) {
  const config = kind === "theme"
    ? {
      select: "#filter-theme",
      search: "#filter-theme-search",
      count: "#filter-theme-count",
      placeholder: "All themes",
      tags: state.puzzleTags.themes,
    }
    : {
      select: "#filter-opening",
      search: "#filter-opening-search",
      count: "#filter-opening-count",
      placeholder: "All openings",
      tags: state.puzzleTags.openingTags,
    };
  const select = $(config.select);
  const selected = select.value;
  const query = $(config.search).value.trim().toLocaleLowerCase();
  const matchingTags = config.tags.filter((tag) =>
    tag.toLocaleLowerCase().includes(query),
  );
  select.replaceChildren(new Option(config.placeholder, ""));
  matchingTags.forEach((tag) => select.add(new Option(tag, tag)));
  if (matchingTags.includes(selected)) select.value = selected;
  $(config.count).textContent = query
    ? `${matchingTags.length} of ${config.tags.length} tags`
    : `${config.tags.length} tags available`;
}

function renderPuzzle(payload) {
  const isNewAttempt = state.puzzle?.attempt_id !== payload.attempt_id;
  state.puzzle = payload;
  if (isNewAttempt) {
    $("#puzzle-advice").textContent = "Show hint";
    $("#puzzle-advice").setAttribute("aria-expanded", "false");
    state.puzzleHintMove = [];
  }
  const attemptFinished = payload.status !== "in_progress";
  const solved = payload.status === "solved" || payload.complete;
  const failed = payload.status === "failed";
  const canPlay = !attemptFinished && !payload.complete;
  if (state.puzzleOrientation === null) {
    state.puzzleOrientation = parseFen(payload.board_fen).turn;
  }
  $("#puzzle-empty").hidden = true;
  $("#puzzle-active").hidden = false;
  $("#active-puzzle-id").textContent = payload.puzzle.puzzle_id;
  $("#puzzle-fen").value = payload.board_fen;
  $("#active-puzzle-title").textContent = solved
    ? "Puzzle solved!"
    : failed ? "Puzzle failed" : "Find the move";
  $("#active-puzzle-rating").textContent = `Rating ${payload.puzzle.rating}`;
  $("#puzzle-next").hidden = !attemptFinished;
  $("#puzzle-retry").hidden = !failed;
  $("#puzzle-advice").hidden = !canPlay;
  $("#puzzle-show-move").hidden = !canPlay;
  if (!canPlay) {
    $("#puzzle-advice").setAttribute("aria-expanded", "false");
    $("#puzzle-advice").textContent = "Show hint";
    state.puzzleHintMove = [];
  }
  renderBoardStatus("#puzzle-turn-label", "#puzzle-turn-indicator", payload, payload.board_fen);
  $("#active-puzzle-tags").innerHTML = [...(payload.puzzle.themes || []), ...(payload.puzzle.opening_tags || [])]
    .map((tag) => `<span class="tag-pill">${escapeHtml(tag)}</span>`).join("");
  renderBoard($("#puzzle-board"), payload.board_fen, {
    orientation: state.puzzleOrientation,
    selected: state.puzzleSelection || null,
    lastMove: [...state.puzzleLastMove, ...state.puzzleHintMove],
    ...boardStatusOptions(payload, payload.board_fen),
    onSquare: canPlay ? (square) => handlePuzzleSquare(square) : null,
    onDrop: canPlay ? (from, to) => handlePuzzleDrop(from, to) : null,
  });
  if (solved) {
    $("#puzzle-feedback").textContent = "You found the full line. Try another puzzle?";
    $("#puzzle-feedback").classList.remove("is-error");
  } else if (failed) {
    $("#puzzle-feedback").textContent = "This attempt is recorded as failed. Would you like to retry this puzzle or try the next one?";
    $("#puzzle-feedback").classList.add("is-error");
  } else {
    $("#puzzle-feedback").textContent = "";
    $("#puzzle-feedback").classList.remove("is-error");
  }
}

async function findPuzzle(event = null) {
  event?.preventDefault();
  window.clearTimeout(state.puzzleCountTimer);
  const params = currentPuzzleFilters();
  state.puzzleFilters = params;
  try {
    const matchingCount = await refreshPuzzleCount(params);
    if (matchingCount === 0) {
      state.puzzle = null;
      state.puzzleLastMove = [];
      state.puzzleHintMove = [];
      state.puzzleSelection = null;
      $("#puzzle-active").hidden = true;
      $("#puzzle-empty").hidden = false;
      return;
    }
    const payload = await request(`/api/puzzles/random?${params.toString()}`);
    state.puzzleLastMove = [];
    state.puzzleHintMove = [];
    state.puzzleOrientation = null;
    state.puzzleSelection = null;
    renderPuzzle(payload);
  } catch (error) {
    state.puzzle = null;
    state.puzzleLastMove = [];
    state.puzzleHintMove = [];
    state.puzzleSelection = null;
    $("#puzzle-active").hidden = true;
    $("#puzzle-empty").hidden = false;
    $("#puzzle-empty-title").textContent = "Could not load a puzzle";
    const message = error instanceof Error ? error.message : String(error);
    $("#puzzle-empty-copy").textContent =
      `The filter request failed: ${message || "An unexpected error occurred."}`;
  }
}

async function submitPuzzleMove(uci) {
  if (!state.puzzle) return;
  clearPuzzleHighlights();
  const payload = await request(`/api/puzzles/attempts/${state.puzzle.attempt_id}/moves`, {
    method: "POST",
    body: JSON.stringify({ uci }),
  });
  state.puzzleSelection = null;
  if (payload.correct) {
    state.puzzleLastMove = [uci.slice(0, 2), uci.slice(2, 4)];
  }
  renderPuzzle(payload);
  if (!payload.correct) {
    withErrorToast(refreshActivity)();
  } else if (payload.complete) {
    withErrorToast(refreshActivity)();
  } else if (payload.opponent_move_uci) {
    $("#puzzle-feedback").textContent = "Good move. The opponent replied; find the next move.";
  } else {
    $("#puzzle-feedback").textContent = "Good move. Continue the line.";
  }
}

async function showPuzzleCorrectMove() {
  if (!state.puzzle) return;
  const payload = await request(
    `/api/puzzles/attempts/${state.puzzle.attempt_id}/show-correct-move`,
    { method: "POST" },
  );
  state.puzzleSelection = null;
  clearPuzzleHighlights();
  state.puzzleLastMove = payload.revealed_move_uci
    ? [payload.revealed_move_uci.slice(0, 2), payload.revealed_move_uci.slice(2, 4)]
    : [];
  renderPuzzle(payload);
  if (payload.complete) {
    $("#puzzle-feedback").textContent = "That was the final move. The puzzle is complete.";
    withErrorToast(refreshActivity)();
  } else {
    $("#puzzle-feedback").textContent = payload.opponent_move_uci
      ? "The next correct move was played and the opponent replied. Continue the line."
      : "The next correct move was played. Continue the line.";
  }
}

async function showPuzzleHint() {
  if (!state.puzzle) return;
  const button = $("#puzzle-advice");
  if (state.puzzleHintMove.length) {
    clearPuzzleHighlights();
    renderPuzzle(state.puzzle);
    return;
  }
  const payload = await request(
    `/api/puzzles/attempts/${state.puzzle.attempt_id}/hint`,
  );
  const move = payload.hint_move_uci;
  state.puzzleHintMove = move
    ? [move.slice(0, 2)]
    : [];
  button.textContent = "Hide hint";
  button.setAttribute("aria-expanded", "true");
  renderPuzzle(state.puzzle);
}

function clearPuzzleHighlights() {
  state.puzzleHintMove = [];
  state.puzzleLastMove = [];
  const button = $("#puzzle-advice");
  if (button) {
    button.textContent = "Show hint";
    button.setAttribute("aria-expanded", "false");
  }
}

async function retryPuzzle() {
  if (!state.puzzle || state.puzzle.status !== "failed") return;
  const payload = await request(
    `/api/puzzles/attempts/${state.puzzle.attempt_id}/retry`,
    { method: "POST" },
  );
  state.puzzleLastMove = [];
  state.puzzleHintMove = [];
  state.puzzleOrientation = null;
  state.puzzleSelection = null;
  renderPuzzle(payload);
}

async function handlePuzzleSquare(square) {
  if (!state.puzzle) return;
  clearPuzzleHighlights();
  if (!state.puzzleSelection) {
    state.puzzleSelection = square;
    renderPuzzle(state.puzzle);
    return;
  }
  const from = state.puzzleSelection;
  state.puzzleSelection = null;
  try {
    await submitPuzzleMove(parseUciInput(`${from}${square}`, null, state.puzzle.board_fen));
  } catch (error) {
    renderPuzzle(state.puzzle);
    $("#puzzle-feedback").textContent = error.status === 422
      ? "That move isn't legal. Try a different move."
      : "Couldn't check that move. Try again.";
    $("#puzzle-feedback").classList.add("is-error");
  }
}

function handlePuzzleDrop(from, to) {
  state.puzzleSelection = from;
  return handlePuzzleSquare(to);
}

async function copyFen(inputSelector) {
  if (!navigator.clipboard?.writeText) {
    throw new Error("Clipboard access is unavailable. Select the FEN text and copy it manually.");
  }
  await navigator.clipboard.writeText($(inputSelector).value);
  showToast("FEN copied. Paste it into the Learning Studio.");
}

async function refreshProfile() {
  const profile = await request("/api/profile");
  $("#profile-elo-input").value = profile.current_elo ?? "";
  $("#profile-source-input").value = profile.elo_source || "";
}

async function refreshActivity() {
  const history = await request("/api/history");
  $("#session-history-count").textContent = history.sessions.length;
  $("#attempt-history-count").textContent = history.puzzle_attempts.length;
  renderSessionHistory(history.sessions);
  renderAttemptHistory(history.puzzle_attempts);
}

function renderSessionHistory(sessions) {
  const body = $("#session-history");
  body.innerHTML = sessions.map((session) => {
    return `<tr><td>${escapeHtml(formatDate(session.updated_at))}</td><td>${session.moves_uci.length}</td><td class="history-actions"><button class="button button-outline button-small" data-session-action="continue" data-session-id="${escapeHtml(session.session_id)}">Continue</button><button class="button button-danger button-small" data-session-action="delete" data-session-id="${escapeHtml(session.session_id)}">Delete</button></td></tr>`;
  }).join("");
  $("#session-history-empty").hidden = sessions.length > 0;
  $(".table-wrap", $("#session-history").closest(".history-card")).hidden = sessions.length === 0;
}

async function handleSavedSessionAction(event) {
  const button = event.target.closest("[data-session-action]");
  if (!button) return;
  const sessionId = button.dataset.sessionId;
  if (button.dataset.sessionAction === "continue") {
    await request(`/api/sessions/${encodeURIComponent(sessionId)}/resume`, {
      method: "POST",
    });
    await loadSession(sessionId);
    showPage("workspace");
    showToast("Saved session continued.");
    return;
  }
  if (!window.confirm("Delete this session and its saved messages? This cannot be undone.")) {
    return;
  }
  await request(`/api/sessions/${encodeURIComponent(sessionId)}`, { method: "DELETE" });
  if (state.session?.session_id === sessionId) {
    await loadSession();
  }
  await refreshActivity();
  showToast("Session deleted.");
}

function renderConversation() {
  const thread = $("#conversation-thread");
  $("#start-tutor-conversation").hidden = state.tutorConversationOpen;
  $("#conversation-thread").hidden = !state.tutorConversationOpen;
  $("#conversation-form").hidden = !state.tutorConversationOpen;
  $("#conversation-start-note").hidden = state.tutorConversationOpen;
  thread.innerHTML = state.messages.length
    ? state.messages.map((message) =>
      `<article class="conversation-message conversation-message-${escapeHtml(message.role)}"><strong>${message.role === "assistant" ? "Tutor" : "You"}</strong><p>${escapeHtml(message.content)}</p></article>`,
    ).join("")
    : '<p class="conversation-empty">Ask a question or note what you are considering about this position.</p>';
  thread.scrollTop = thread.scrollHeight;
}

function startTutorConversation() {
  state.tutorConversationOpen = true;
  renderConversation();
  $("#conversation-input").focus();
}

async function sendConversationMessage(event) {
  event.preventDefault();
  const input = $("#conversation-input");
  const content = input.value.trim();
  if (!content || !state.session) return;
  const message = await request(`/api/sessions/${state.session.session_id}/messages`, {
    method: "POST",
    body: JSON.stringify({ content }),
  });
  state.messages.push(message);
  state.tutorConversationOpen = true;
  renderConversation();
  input.value = "";
}

function renderAttemptHistory(attempts) {
  const body = $("#attempt-history");
  body.innerHTML = attempts.map((attempt) =>
    `<tr><td>${escapeHtml(attempt.puzzle_id)}</td><td>${escapeHtml(formatDate(attempt.started_at))}</td><td>${escapeHtml(attempt.status)}</td><td>${attempt.moves_uci.length}</td></tr>`,
  ).join("");
  $("#attempt-history-empty").hidden = attempts.length > 0;
  $(".table-wrap", $("#attempt-history").closest(".history-card")).hidden = attempts.length === 0;
}

function formatDate(value) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "—" : date.toLocaleString([], { dateStyle: "medium", timeStyle: "short" });
}

async function saveProfile(event) {
  event.preventDefault();
  const eloValue = $("#profile-elo-input").value.trim();
  const sourceValue = $("#profile-source-input").value.trim();
  const update = {
    current_elo: eloValue ? Number(eloValue) : null,
    elo_source: sourceValue || null,
  };
  const profile = await request("/api/profile", {
    method: "PUT",
    body: JSON.stringify(update),
  });
  $("#profile-elo-input").value = profile.current_elo ?? "";
  $("#profile-source-input").value = profile.elo_source || "";
  showToast("Learner profile saved.");
}

async function loadSettings() {
  const settings = await request("/api/settings");
  $("#setting-database-path").textContent = settings.database_path;
  setSettingStatus("#setting-stockfish", settings.stockfish_available, settings.stockfish_available ? "Available" : "Unavailable");
}

function setSettingStatus(selector, ready, text) {
  const element = $(selector);
  element.classList.toggle("is-ready", ready);
  element.classList.toggle("is-unavailable", !ready);
  element.lastChild.textContent = text;
}

async function createSession() {
  stopLearningAnalysis();
  state.learningAnalysis = null;
  $("#learning-evaluation").hidden = true;
  $("#toggle-learning-evaluation").textContent = "Show evaluation";
  $("#toggle-learning-evaluation").setAttribute("aria-expanded", "false");
  const newSession = await request("/api/sessions", {
    method: "POST",
    body: JSON.stringify({ fen: STARTING_FEN }),
  });
  if (state.session?.board_mode && state.session.board_mode !== newSession.board_mode) {
    state.session = await request(`/api/sessions/${newSession.session_id}/mode`, {
      method: "PUT",
      body: JSON.stringify({ mode: state.session.board_mode }),
    });
  } else {
    state.session = newSession;
  }
  state.variations = [];
  state.activeVariationId = null;
  state.selectedSquare = null;
  state.editorPieces = null;
  state.highlights = { squares: [], moves: [], limit: 4 };
  state.lastMove = [];
  state.messages = [];
  state.tutorConversationOpen = false;
  await loadSession(state.session.session_id);
  showPage("workspace");
  showToast("Previous study session saved. New one started.");
}

function bindEvents() {
  $("#auth-form").addEventListener("submit", submitAuth);
  $("#auth-toggle").addEventListener("click", () => {
    showAuth(state.authMode === "register" ? "login" : "register");
  });
  $("#logout-button").addEventListener("click", withErrorToast(signOut));
  $("#copy-free-play-fen").addEventListener("click", withErrorToast(() => copyFen("#free-play-fen")));
  $("#copy-puzzle-fen").addEventListener("click", withErrorToast(() => copyFen("#puzzle-fen")));
  $("#free-play-undo").addEventListener("click", () => {
    const previous = state.freePlayHistory.pop();
    if (!previous) return;
    state.freePlayFen = previous.fen;
    state.freePlayStatus = previous.status;
    const lastMove = state.freePlayHistory[state.freePlayHistory.length - 1];
    state.freePlayLastMove = lastMove
      ? [lastMove.move_uci.slice(0, 2), lastMove.move_uci.slice(2, 4)]
      : [];
    state.freePlaySelectedSquare = null;
    renderFreePlay();
    queueFreePlayAnalysis();
  });
  $("#free-play-reset").addEventListener("click", () => {
    state.freePlayFen = STARTING_FEN;
    state.freePlayHistory = [];
    state.freePlayStatus = { isCheck: false, isCheckmate: false, isStalemate: false };
    state.freePlaySelectedSquare = null;
    state.freePlayLastMove = [];
    renderFreePlay();
    queueFreePlayAnalysis();
  });
  $("#toggle-learning-evaluation").addEventListener("click", () => {
    const panel = $("#learning-evaluation");
    const button = $("#toggle-learning-evaluation");
    panel.hidden = !panel.hidden;
    const visible = !panel.hidden;
    button.textContent = visible ? "Hide evaluation" : "Show evaluation";
    button.setAttribute("aria-expanded", String(visible));
    renderLearningEngineArrow();
    if (visible) {
      queueLearningAnalysis();
    } else {
      stopLearningAnalysis();
      $("#learning-eval-status").textContent = "Evaluation paused";
    }
  });
  $$(".nav-link[data-page]").forEach((button) => {
    button.addEventListener("click", () => showPage(button.dataset.page));
  });
  $("#new-session").addEventListener("click", withErrorToast(createSession));
  $("#load-fen").addEventListener("click", withErrorToast(loadFenInput));
  $("#fen-input").addEventListener("paste", () => {
    window.setTimeout(() => withErrorToast(loadFenInput)(), 0);
  });
  $("#undo-main").addEventListener("click", withErrorToast(async () => {
    state.session = await request(`/api/sessions/${state.session.session_id}/undo`, { method: "POST" });
    state.lastMove = state.session.moves_uci.slice(-1).flatMap((move) => [move.slice(0, 2), move.slice(2, 4)]);
    renderSession();
  }));
  $("#reset-main").addEventListener("click", withErrorToast(async () => {
    state.session = await request(`/api/sessions/${state.session.session_id}/reset`, { method: "POST" });
    state.lastMove = [];
    renderSession();
    showToast("Position reset to the session start.");
  }));
  $("#toggle-editor").addEventListener("click", () => {
    if ($("#editor-panel").hidden) initializeEditor();
    else {
      state.editorPieces = null;
      $("#editor-panel").hidden = true;
      refreshMainBoard();
    }
  });
  $("#close-editor").addEventListener("click", () => {
    state.editorPieces = null;
    $("#editor-panel").hidden = true;
    refreshMainBoard();
  });
  $("#editor-clear").addEventListener("click", () => {
    state.editorSelection = "erase";
    renderPalette();
    showToast("Select a square on the board to clear it.");
  });
  $("#editor-clear-board").addEventListener("click", () => {
    state.editorPieces = {};
    $("#editor-castling").value = "";
    $("#editor-ep").value = "";
    state.selectedSquare = null;
    refreshMainBoard();
  });
  $("#editor-reset-board").addEventListener("click", () => {
    loadEditorPosition(STARTING_FEN);
    refreshMainBoard();
  });
  $("#editor-turn").addEventListener("change", refreshMainBoard);
  $("#editor-castling").addEventListener("input", refreshMainBoard);
  $("#editor-ep").addEventListener("input", refreshMainBoard);
  $("#apply-editor").addEventListener("click", withErrorToast(applyEditor));
  $("#create-variation").addEventListener("click", withErrorToast(async () => {
    const variation = await request(`/api/sessions/${state.session.session_id}/variations`, {
      method: "POST",
      body: JSON.stringify({ name: `Variation ${state.variations.length + 1}` }),
    });
    state.variations.push(variation);
    state.activeVariationId = variation.variation_id;
    renderVariations();
  }));
  $("#variation-select").addEventListener("change", (event) => {
    state.activeVariationId = event.target.value;
    state.variationSelection = null;
    renderVariations();
  });
  $("#undo-variation").addEventListener("click", withErrorToast(async () => {
    const variation = state.variations.find((item) => item.variation_id === state.activeVariationId);
    const updated = await request(`/api/sessions/${state.session.session_id}/variations/${variation.variation_id}/undo`, { method: "POST" });
    state.variations = state.variations.map((item) => item.variation_id === updated.variation_id ? updated : item);
    renderVariations();
  }));
  $("#reset-variation").addEventListener("click", withErrorToast(async () => {
    const variation = state.variations.find((item) => item.variation_id === state.activeVariationId);
    const updated = await request(`/api/sessions/${state.session.session_id}/variations/${variation.variation_id}/reset`, { method: "POST" });
    state.variations = state.variations.map((item) => item.variation_id === updated.variation_id ? updated : item);
    renderVariations();
  }));
  $("#puzzle-filter-form").addEventListener("submit", withErrorToast(findPuzzle));
  $("#filter-theme-search").addEventListener("input", () => populatePuzzleTagSelect("theme"));
  $("#filter-opening-search").addEventListener("input", () => populatePuzzleTagSelect("opening"));
  $("#filter-theme").addEventListener("change", () => {
    $("#filter-theme-search").value = "";
    populatePuzzleTagSelect("theme");
    schedulePuzzleCountRefresh();
  });
  $("#filter-opening").addEventListener("change", () => {
    $("#filter-opening-search").value = "";
    populatePuzzleTagSelect("opening");
    schedulePuzzleCountRefresh();
  });
  $("#filter-min-rating").addEventListener("input", schedulePuzzleCountRefresh);
  $("#filter-max-rating").addEventListener("input", schedulePuzzleCountRefresh);
  $("#puzzle-retry").addEventListener("click", withErrorToast(retryPuzzle));
  $("#puzzle-next").addEventListener("click", withErrorToast(findPuzzle));
  $("#puzzle-show-move").addEventListener("click", withErrorToast(showPuzzleCorrectMove));
  $("#puzzle-advice").addEventListener("click", withErrorToast(showPuzzleHint));
  $("#profile-form").addEventListener("submit", withErrorToast(saveProfile));
  $("#conversation-form").addEventListener("submit", withErrorToast(sendConversationMessage));
  $("#start-tutor-conversation").addEventListener("click", startTutorConversation);
  $("#session-history").addEventListener("click", withErrorToast(handleSavedSessionAction));
}

async function initialize() {
  bindEvents();
  try {
    const account = await request("/api/auth/me");
    await startWorkspace(account);
  } catch (error) {
    if (error.status === 401) {
      showAuth("register");
    } else {
      showAuth("register", error.message || "The workspace could not be loaded.");
    }
  }
}

document.addEventListener("DOMContentLoaded", initialize);
