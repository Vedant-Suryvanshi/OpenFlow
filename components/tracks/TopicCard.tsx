import Link from "next/link";
import { DirectionIcon } from "@/components/navigation/NavigationLink";
import { isDrill, type Question } from "@/lib/catalog";
import { topicAnchor } from "@/lib/learning-tracks";
import styles from "./TopicCard.module.css";

function exerciseKind(question: Question) {
  return "referenceSql" in question ? "SQL" : isDrill(question) ? "Python" : "Quiz";
}

export function TopicCard({ topic }: { topic: { title: string; questions: Question[] } }) {
  const anchor = topicAnchor(topic);
  const count = topic.questions.length;

  return (
    <article id={anchor} tabIndex={-1} aria-labelledby={`${anchor}-title`} className={styles.card}>
      <div className={styles.header}>
        <span className={styles.icon}>
          <svg width="23" height="23" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
            <rect x="4" y="3" width="16" height="18" rx="2" />
            <path d="M8 8h8M8 12h8M8 16h5" />
          </svg>
        </span>
        <div className={styles.heading}>
          <h3 id={`${anchor}-title`}>{topic.title}</h3>
          <p>{count} {count === 1 ? "exercise" : "exercises"}</p>
        </div>
      </div>
      <ul className={styles.list}>
        {topic.questions.map(question => (
          <li key={question.id}>
            <Link className={styles.exercise} href={`/practice/${question.id}`} prefetch={false}>
              <div className={styles.exerciseBody}>
                <span className={styles.exerciseTitle}>{question.title}</span>
                <span className={styles.meta}>
                  <span>{exerciseKind(question)}</span>
                  <span aria-hidden="true">·</span>
                  <span className={`${styles.level} ${styles[question.level.toLowerCase()] ?? ""}`}>{question.level}</span>
                </span>
              </div>
              <span className={styles.arrow}><DirectionIcon /></span>
            </Link>
          </li>
        ))}
      </ul>
    </article>
  );
}
