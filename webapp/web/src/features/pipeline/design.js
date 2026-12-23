// What the Pipeline page says about each module. `entry` is the script (and function) the diagram follows.
export const MODULES = {
  ingestion: { title: 'Ingestion', sub: 'Split and embed', entry: 'scripts/rag/build_index.py', fn: 'build_index()',
    what: 'Turns the documents into something a question can be matched against.' },
  retrieval: { title: 'Retrieval', sub: 'Find the top 5', entry: 'src/pipeline.py', fn: 'retail_rag_agent()',
    what: 'Picks the pieces of text the model gets to read.' },
  generation: { title: 'Generation', sub: 'Write the answer', entry: 'src/generation/generator.py', fn: 'generate_answer()',
    what: 'Builds the prompt, calls the model, and checks what comes back.' },
  evaluation: { title: 'Evaluation', sub: 'Score each layer', entry: 'scripts/rag/run_eval.py', fn: 'run_eval()',
    what: 'Asks every test question once, then three separate scripts score the answers.' },
}

// Design notes: what was decided and what it means, in one or two plain sentences. `node` is the step a note belongs to.
export const NOTES = {
  ingestion: [
    { node: 'articles', tag: 'choice', title: 'Two articles are out of date on purpose',
      text: 'They still state old rules, such as a 24-hour limit on cancelling that the policy does not have. This tests whether the assistant follows the policy.' },
    { node: 'split', tag: 'choice', title: 'Cut only where a line ends',
      text: 'A long section is cut at a line break, never in the middle of a sentence, so each chunk still reads normally on its own.' },
    { node: 'gate', tag: 'limit', title: '500 characters is probably too long',
      text: 'Chunks of 300 found the right text for more questions. Switching means answering and labelling every question again, so it has not been done.' },
    { node: 'embed', tag: 'tried', title: 'Embedding the heading with the text',
      text: 'Many guides recommend it. Here it found the right text for fewer questions, so only the text itself is embedded.' },
  ],
  retrieval: [
    { node: 'gate', tag: 'choice', title: 'Search, or read everything',
      text: 'The knowledge base is small enough to fit in one prompt. Keeping both ways makes it possible to check whether searching is worth it.' },
    { node: 'embed', tag: 'choice', title: 'Questions get their own mode',
      text: 'A short question and a long paragraph look different even when they are about the same thing. The embedding model has one mode for each.' },
    { node: 'search', tag: 'limit', title: 'The policy often loses to the articles',
      text: 'Articles are written the way customers talk, so they look closer to the question. The official rule can then miss the top 5.' },
    { node: 'out', tag: 'limit', title: 'It never says "nothing found"',
      text: 'There are always 5 chunks, even for a question the documents cannot answer. Refusing is left to the model.' },
  ],
  generation: [
    { node: 'system', tag: 'choice', title: 'The policy wins',
      text: 'When two texts disagree, the prompt tells the model to follow the policy. If the policy says nothing, the newest article counts.' },
    { node: 'call', tag: 'choice', title: 'Try again only when the service failed',
      text: 'A busy server may work a few seconds later. A badly formed answer is the model\'s own mistake, so it is saved as an error and counted.' },
    { node: 'cite', tag: 'limit', title: 'A wrong citation does not stop the answer',
      text: 'If the model cites a chunk it was not given, the code only writes a warning. The evaluation counts these cases later.' },
  ],
  evaluation: [
    { node: 'laneA', tag: 'choice', title: 'Each layer has its own score',
      text: 'If the right text was not found, fix the search. If it was found and the answer is still wrong, look at the prompt or the model.' },
    { node: 'judges', tag: 'choice', title: 'The two judges see different things',
      text: 'One gets the reference answer, the other gets the chunks. An answer copied from an outdated article can pass the second and still fail the first.' },
    { node: 'report', tag: 'choice', title: 'The judge is tested as well',
      text: 'Its verdicts are compared with labels made by hand, to see how far it can be trusted.' },
    { node: 'report', tag: 'limit', title: 'The judge is too kind',
      text: 'It lets some wrong answers pass, so its score can come out too high. The labels made by hand stay the main score.' },
  ],
}
// One saved question per way through a module's script. `run`: which saved run it comes from.
export const RUNS = { retrieved: 'ad3401cb', full_kb: '5e7de996' }
export const CASES = {
  retrieval: [
    { run: 'retrieved', gid: 'g007', label: 'Right text found' },
    { run: 'retrieved', gid: 'g004', label: 'Right text missed' },
    { run: 'retrieved', gid: 'g005', label: 'Nothing to find' },
    { run: 'full_kb', gid: 'g004', label: 'Read everything' },
  ],
  generation: [
    { run: 'retrieved', gid: 'g007', label: 'Normal answer' },
    { run: 'retrieved', gid: 'g005', label: 'Refusal' },
    { run: 'retrieved', gid: 'g014', label: 'Invented citation' },
    { run: 'retrieved', gid: 'g028', label: 'Service failed' },
  ],
  evaluation: [
    { run: 'retrieved', gid: 'g007', label: 'All checks pass' },
    { run: 'retrieved', gid: 'g004', label: 'Wrong answer' },
    { run: 'retrieved', gid: 'g009', label: 'Invented citation' },
    { run: 'full_kb', gid: 'g004', label: 'Run without search' },
  ],
}
export const TAGS = { choice: 'Design choice', limit: 'Known limit', tried: 'Tried, not kept' }
