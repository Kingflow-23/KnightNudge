# KnightNudge — Product Idea Sheet

**Think. Play. Analyse. Understand.**

## 1. Product vision

KnightNudge is a conversation-first Socratic AI chess tutor designed to help learners understand chess positions, improve their reasoning and develop stronger decision-making skills.

Rather than simply telling learners which moves are best, KnightNudge guides them through a structured conversation. It asks questions, examines their reasoning, challenges incorrect assumptions and progressively provides assistance when necessary.

The learner remains responsible for the thinking. The tutor provides guidance, verification and explanations.

KnightNudge combines four main elements:

- A conversational AI tutor.
- An interactive chessboard.
- Deterministic chess analysis tools, including a chess engine.
- A learner profile and a structured exercise database.

**Core principle: KnightNudge teaches learners how to think about chess positions, not simply which moves to play.**

## 2. Target interaction model

KnightNudge is built around a conversation between the learner and the tutor.

The learner can introduce a position and explain what they want to understand. Alternatively, they can provide only the position and let KnightNudge initiate the discussion.

The tutor must never assume that it knows the learner's difficulty without conversational evidence.

### 2.1 Starting a learning session

The learner has two ways to introduce a position:

**Option A — Provide a FEN**

The learner pastes a FEN string into the application.

KnightNudge:
- Validates the FEN.
- Reconstructs the chessboard.
- Identifies the side to move.
- Checks the position's validity.
- Saves the valid pasted position to the active learning session immediately.
- Prepares the chess analysis context.

The learner can optionally describe their problem, question or observation about the position.

**Option B — Create a position**

The learner can construct a position manually through a position editor.

The editor allows the learner to:
- Place and remove pieces.
- Select piece colours.
- Set the side to move.
- Configure relevant position information, including castling rights and en passant where applicable.

Starting a position through the editor creates a new learning session. It does not modify an existing discussion.

### 2.2 Conversation initiation

There are two possible starting behaviours.

**When the learner provides a specific problem:**

The tutor uses the learner's description to guide the discussion.

Example:

Learner: "I don't understand why my position is considered bad. I feel like I have enough space."

KnightNudge: "Let's examine that. You believe your space advantage should compensate for the weaknesses in your position. Which of your pieces do you think is currently best placed?"

**When the learner provides no problem or question:**

The tutor initiates a general, position-aware discussion.

Example:

KnightNudge: "Take a moment to assess the position. What do you think are its main strengths and weaknesses? Which side would you rather play, and why?"

The opening message must be dynamically generated using:
- The current position.
- Verified chess analysis.
- Relevant learner history.
- The context and objective of the session.

It must not rely on a fixed opening sentence or repetitive generic template.

## 3. Socratic teaching approach

KnightNudge must behave as a strongly Socratic tutor.

It should primarily guide learners through questions rather than immediately providing answers.

The tutor should:
- Ask questions that encourage independent reasoning.
- Identify incorrect assumptions.
- Challenge unsupported conclusions.
- Help learners discover tactical and positional ideas.
- Adapt its questions according to the learner's responses.
- Explain concepts when appropriate.

### 3.1 Progressive assistance

The tutor follows a progressive assistance model:

1. Ask a guiding question.
2. Provide a small hint if the learner struggles.
3. Give a more explicit hint if necessary.
4. Demonstrate one worked step when appropriate.
5. Provide a complete explanation or reveal the answer when necessary.

The tutor must not keep the learner trapped in an endless sequence of questions.

It should recognise when the learner is stuck and provide enough assistance to make progress.

## 4. Chess statement verification

A central requirement of KnightNudge is that it must not automatically accept everything the learner says.

The tutor must verify chess-related claims against the actual position before accepting them as facts or building further reasoning on them.

Examples include:
- Whether a piece attacks another piece or square.
- Whether a piece defends another piece.
- Whether a pawn is adequately defended.
- Whether a move is legal.
- Whether a pin or fork exists.
- Whether a threat is genuine.
- Whether a tactical idea works.
- Whether a positional assessment is supported by the position.

### 4.1 Verification process

When the learner makes a chess statement:

1. The conversation system identifies the claim.
2. The chess verification layer checks it against the current position.
3. The tutor receives the verification result and its confidence.
4. The tutor responds accordingly.

Possible outcomes:

**Correct claim:** The tutor acknowledges the reasoning and continues.

**Incorrect claim:** The tutor challenges the statement and helps the learner identify the mistake.

**Partially correct claim:** The tutor identifies what is correct and what needs further examination.

**Uncertain claim:** The tutor avoids presenting an unverified conclusion as fact. It requests clarification or performs additional analysis.

The LLM must not be the sole authority on chess correctness.

## 5. Natural-language move interpretation

Learners should be able to discuss and propose moves naturally through conversation.

For example:

Learner: "I think I should play Nxe5."

KnightNudge must:
1. Detect that the learner is proposing a move.
2. Interpret the intended chess move.
3. Check its legality in the current position.
4. Identify the corresponding source and destination squares.
5. Display the proposed move on the board.
6. Ask the learner to confirm that this is the intended move.

Example:

KnightNudge: "Did you mean Nxe5, moving your knight from f3 to e5?"

The tutor proceeds only after the learner confirms the interpretation.

### 5.1 Ambiguous move interpretation

If the tutor cannot confidently understand the intended move, it must ask the learner to make the move directly on the chessboard and provide a short comment explaining the intention.

This interaction is used only when necessary.

The system should avoid requesting additional input when the move has already been interpreted confidently.

### 5.2 Remove the independent move-submission feature

The learner does not independently submit moves as a separate answer-submission workflow.

Instead:
- The tutor controls the main board.
- The tutor displays moves relevant to the conversation.
- The learner confirms or rejects an interpreted move.
- The learner may interact directly with the board when the tutor explicitly enables it.

The board is primarily a shared visual reference for the conversation.

## 6. Tutor-controlled interactive chessboard

The chessboard is an integral part of the teaching experience.

It must remain synchronised with the conversation and the underlying chess position.

### 6.1 Main board

The main board:
- Represents the current learning position.
- Is controlled by KnightNudge.
- Displays moves and position changes discussed during the conversation.
- Does not allow unrestricted learner manipulation.
- Can temporarily enable learner interaction when the tutor requires direct input.

The tutor decides when direct board interaction is necessary.

### 6.2 Side variations

KnightNudge can initiate a side variation when exploring a hypothetical move or continuation.

Side variations:
- Start from the original problem position.
- Have an independent move history.
- Have separate conversational context.
- Do not modify the main position or main discussion.
- Can be replaced by another side variation.
- Use the same visual chessboard, with switchable main and side modes.

The learner does not have unrestricted control over the side variation either.

KnightNudge controls the variation and enables learner board interaction only when required, such as when it needs the learner to demonstrate a move or clarify an intention.

Returning to main mode restores the original main position and conversation context.

## 7. Contextual chessboard highlighting

KnightNudge must be able to highlight pieces and squares while discussing them.

The objective is to ensure that the learner and tutor are referring to the same elements of the position.

### 7.1 Highlight behaviour

When the tutor discusses a specific piece, it can highlight that piece or its square in yellow.

Examples:

- "Your knight on f3 is currently supporting the centre."
- The knight on f3 is highlighted in yellow.

- "Black's bishop on c5 is putting pressure on your position."
- The bishop on c5 is highlighted in yellow.

The highlighting should be synchronised with the tutor's message.

It should help learners follow explanations without requiring them to locate every piece manually.

### 7.2 Highlighting rules and visual clarity

The system must avoid excessive highlighting.

The following rules apply:

1. Only highlight pieces or squares relevant to the current explanation.
2. Clear outdated highlights when the conversation moves to a different subject.
3. Avoid keeping unrelated highlights active simultaneously.
4. When explaining a relationship between two pieces, highlight only those relevant pieces.
5. When explaining a complex sequence, use sequential highlighting rather than displaying every relevant square at once.
6. Avoid colouring large portions of the board unless the explanation genuinely requires it.

The highlighting system should prioritise clarity over visual complexity.

A configurable limit on simultaneously highlighted elements should be implemented and tested. A small number of active highlights should be the default.

If several pieces or squares need to be explained, the tutor should introduce them progressively.

### 7.3 Highlighting assessment

The highlighting system must be evaluated to determine whether it:
- Improves the learner's understanding.
- Helps identify the pieces being discussed.
- Reduces confusion during explanations.
- Becomes distracting when several elements are highlighted.
- Remains understandable during side variations.

## 8. Chess engine and deterministic verification

KnightNudge must use deterministic chess tools to verify chess information.

Suggested tools:
- Stockfish for position evaluation and tactical analysis.
- python-chess for board representation, FEN handling, legal move validation and move generation.

The LLM must not independently determine chess legality or invent engine evaluations.

### 8.1 Separate types of validation

The system must distinguish between:

**Move legality:** Is the move legal in the current position?

**Tactical validity:** Does the move work against the opponent's possible responses?

**Positional evaluation:** What does the move achieve or concede?

**Conceptual understanding:** Does the learner understand why the move or position matters?

These are different questions and must not be treated as one validation operation.

### 8.2 Confidence and uncertainty

The tutor must estimate its confidence before confirming a chess claim or giving potentially consequential guidance.

When verification is incomplete or uncertain:
- It must not present the result as certain.
- It should request clarification or additional analysis.
- It should avoid giving an unsupported hint.

A wrong hint can teach the learner an incorrect concept, so correctness takes priority over conversational fluency.

## 9. Position evaluation bar

KnightNudge should provide the possibility of displaying a chess evaluation bar.

The evaluation bar represents the engine's assessment of the position and helps learners visualise which side has the advantage.

### 9.1 Evaluation bar during the session

The evaluation bar should not necessarily be visible from the beginning.

The Socratic tutor should first encourage independent assessment rather than immediately exposing the engine's judgement.

The system may make the evaluation available when it is pedagogically relevant, but it should not reveal it prematurely in a way that undermines the learning objective.

### 9.2 End-of-session evaluation

At the end of a learning session, the learner should be able to view the evaluation bar.

It can provide:
- The engine's final evaluation of the relevant position.
- Which side has the advantage.
- A visual representation of the evaluation.
- A comparison with the initial position when meaningful.

The evaluation must be calculated from the correct board state and clearly labelled with the engine's perspective and evaluation convention.

The evaluation bar is a supporting analytical tool, not a replacement for the tutor's explanation.

## 10. Concept identification

KnightNudge should identify the chess concepts that emerge during the conversation.

Concept identification must be based primarily on:
- The learner's explanations.
- Their reasoning.
- Their mistakes and misconceptions.
- Their responses to guiding questions.
- Their demonstrated understanding.

The engine can provide supporting evidence, but it should not automatically determine what the learner understands.

### 10.1 Concept confirmation

When the tutor identifies a possible learning difficulty, it proposes the concept to the learner.

Example:

KnightNudge: "It seems that you are having difficulty recognising when a pawn is vulnerable to multiple attackers. Would you say this is what you want to work on?"

The learner can confirm or correct the interpretation.

The tutor should not record a concept as a demonstrated weakness based on a single ambiguous statement.

## 11. Exercise and assessment system

After the discussion, KnightNudge can assess the learner's understanding of the identified concept.

### 11.1 Exercise selection

The default assessment consists of three relevant exercises, presented one at a time.

Exercise selection considers:
- The identified concept.
- The learner's current Elo.
- Previous performance.
- Previously completed exercises.
- Relevant learner history.

Elo is used as an initial difficulty indicator, not as the only determinant.

### 11.2 Exercise interaction

The learner solves each exercise through the conversation.

The tutor:
- Observes the learner's reasoning.
- Verifies proposed moves.
- Displays relevant moves on the board.
- Provides progressive hints when necessary.
- Records the learner's understanding.

The learner can postpone or skip the assessment.

If no suitable exercise exists in the database, the tutor must explain that an appropriate assessment is unavailable rather than selecting an unrelated puzzle.

### 11.3 Puzzle database

The puzzle database supports assessment but does not limit the tutor's ability to discuss chess concepts.

It should contain structured information such as:
- Position FEN.
- Correct solution.
- Relevant concepts.
- Difficulty.
- Expected reasoning.
- Common misconceptions.
- Explanation and hint progression.
- Source and validation information.

The database should be extensible so that additional chess concepts and exercises can be introduced.

## 12. Learner profile and memory

KnightNudge maintains a record of what the learner has demonstrated during learning sessions.

### 12.1 Learner information

The profile can contain:
- Current Elo and its source.
- Discussed concepts.
- Demonstrated understanding.
- Identified misconceptions.
- Assessment results.
- Completed exercises.
- Areas requiring further practice.

The system must distinguish between a concept being discussed and a concept being demonstrated as understood.

### 12.2 Session memory

Session memory is essential for the MVP.

The tutor must remember the conversation, relevant positions, learner reasoning and previous questions within the current session.

It uses this information to avoid repetition and adapt its next questions.

The current application persists session positions and conversation messages,
but no tutor currently reads that data or generates responses.

### 12.3 Cross-session memory

Completed learning sessions, puzzle attempts, and profile metadata are already
stored per learner. Using that history to adapt tutoring across sessions remains
a possible extension.

It can allow KnightNudge to remember previous difficulties, completed exercises and demonstrated progress.

If implemented, learners must have appropriate visibility and control over stored information.

## 13. Technical architecture

The system should be modular, separating conversation, chess correctness and learning management.

### Main components

**1. Conversation manager**
- Maintains conversation context.
- Tracks the current session and active mode.
- Coordinates messages and tool results.

**2. Socratic tutor**
- Generates questions and explanations.
- Applies progressive assistance.
- Adapts responses to learner reasoning.

**3. Move interpreter**
- Identifies proposed moves in natural language.
- Resolves ambiguous notation.
- Requests confirmation when a move is understood.
- Requests board input and an explanatory comment when it cannot resolve the move.

**4. Chess verification layer**
- Validates chess claims.
- Checks move legality.
- Requests tactical and positional analysis.
- Returns structured results and confidence information.

**5. Position manager**
- Manages FEN and board states.
- Tracks the current position.
- Maintains the main position independently from variations.

**6. Chessboard interface**
- Displays positions and moves.
- Synchronises with conversation context.
- Supports controlled learner interaction.

**7. Highlight manager**
- Identifies relevant pieces and squares.
- Controls yellow highlights.
- Clears outdated highlights.
- Enforces limits to prevent visual clutter.

**8. Variation manager**
- Creates and manages side variations.
- Maintains separate variation history and context.
- Controls when learner interaction is enabled.

**9. Chess engine**
- Uses Stockfish for evaluation and analysis.
- Provides verified chess information to the tutor.

**10. Concept identifier**
- Extracts potential concepts and misconceptions from conversation evidence.
- Proposes concepts for learner confirmation.

**11. Puzzle database and exercise selector**
- Stores curated exercises.
- Selects relevant assessments based on learner context.

**12. Learner profile**
- Stores learner progress and session information.
- Supports adaptation based on demonstrated understanding.

**13. Evaluation manager**
- Records exercise performance.
- Tracks tutor correctness and confidence.
- Supports systematic testing of teaching behaviour and interface features.

## 14. Recommended MVP scope

The MVP should demonstrate the complete core learning cycle without attempting to implement every possible chess-learning feature.

### Essential MVP features

1. FEN-based session creation.
2. Manual position creation.
3. Conversation-first interaction.
4. Dynamically generated opening questions.
5. Socratic questioning and progressive assistance.
6. Natural-language move interpretation.
7. Move confirmation and ambiguity handling.
8. Deterministic chess claim and move verification.
9. Tutor-controlled main chessboard.
10. Tutor-controlled side variations.
11. Contextual piece and square highlighting.
12. Engine-supported position analysis.
13. Conversation-based concept identification.
14. Learner confirmation of identified concepts.
15. Curated exercise database.
16. Three-exercise assessment flow.
17. Session memory and progress summary.
18. End-of-session evaluation bar.

### Possible extensions

- Cross-session learner history.
- Adaptive teaching preferences.
- Larger puzzle database.
- More advanced visual explanations.
- Comparison of initial and final position evaluations.
- More detailed progress analytics.

## 15. Evaluation and responsible AI

KnightNudge must be evaluated beyond whether it can produce a convincing demonstration.

The evaluation should include at least 30 synthetic learner scenarios, without using real learner or client data.

Scenarios should test:
- Correct and incorrect chess statements.
- Ambiguous move proposals.
- Illegal moves.
- Incorrect tactical assumptions.
- Misunderstood piece relationships.
- Learners who struggle or repeatedly make mistakes.
- Premature answer disclosure.
- Incorrect hints.
- Confidence calibration.
- Side variation handling.
- Contextual highlighting and visual clutter.
- Learner understanding after assessment.

The evaluation should separately measure how often KnightNudge accepts an incorrect answer, provides a misleading hint or states a false chess fact.

The project should also assess the NIST AI Risk Management Framework criteria:
- Valid and reliable.
- Safe.
- Secure and resilient.
- Accountable and transparent.
- Explainable and interpretable.
- Privacy-enhanced.
- Fair.

The highlighting and evaluation-bar features should be tested as interface and learning-support features, not assumed to be beneficial simply because they are available.

## 16. Success criteria

KnightNudge will be successful if it can:

- Maintain a meaningful Socratic conversation over multiple turns.
- Correctly verify chess statements and proposed moves.
- Avoid agreeing with incorrect learner reasoning.
- Interpret natural-language move proposals reliably.
- Ask for clarification when interpretation is uncertain.
- Keep the main position and side variations separate.
- Use the chessboard to support explanations without overwhelming the learner.
- Highlight the correct pieces and squares at the appropriate time.
- Avoid exposing engine evaluations too early.
- Identify learning concepts from conversational evidence.
- Select relevant exercises.
- Record what the learner has demonstrated.
- Recognise uncertainty and avoid misleading guidance.

## 17. Product identity

KnightNudge is not a chess engine with a chatbot attached.

It is a conversational learning system in which:

- The learner provides the position and explains their thinking.
- The tutor leads the learning conversation.
- Chess tools verify factual claims and move consequences.
- The board visualises the discussion.
- The highlighting system connects language to the board.
- The exercise system checks understanding.
- The learner profile records demonstrated progress.

**KnightNudge — Think. Play. Analyse. Understand.**