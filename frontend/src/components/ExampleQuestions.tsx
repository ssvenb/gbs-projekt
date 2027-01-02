const questions = [
  'Welche Urkunden wurden 1471 in Regensburg ausgestellt? Nenne höchstens fünf Beispiele mit Quellen.',
  'Welche Ausstellungsorte sind in Heft 4 für 1442 belegt? Nenne höchstens fünf.',
  'Wie viele Regesten aus Heft 4 stammen aus 1442? Nenne die Zahl und zwei Beispiele mit Quellen.',
]

export function ExampleQuestions({ onSelect, disabled }: { onSelect: (question: string) => void; disabled: boolean }) {
  return (
    <div className="example-questions" aria-label="Beispielfragen">
      <p>Zum Einstieg:</p>
      <div className="example-question-list">
        {questions.map((question) => (
          <button key={question} type="button" disabled={disabled} onClick={() => onSelect(question)}>{question}</button>
        ))}
      </div>
    </div>
  )
}
