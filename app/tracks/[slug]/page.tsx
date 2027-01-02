import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { getTrackTopics, learningTracks } from "@/lib/learning-tracks";
import { TrackHero } from "@/components/tracks/TrackHero";
import { TopicCard } from "@/components/tracks/TopicCard";
import { TopicHashFocus } from "@/components/tracks/TopicHashFocus";
import styles from "@/components/tracks/TopicCard.module.css";

type Props = { params: Promise<{ slug: string }> };

export function generateStaticParams() {
  return learningTracks.map(({ slug }) => ({ slug }));
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { slug } = await params;
  const track = learningTracks.find(item => item.slug === slug);
  if (!track) return { title: "Track not found · OpenFlow" };
  return { title: `${track.title} · OpenFlow`, description: track.description };
}

export default async function TrackPage({ params }: Props) {
  const { slug } = await params;
  const track = learningTracks.find(item => item.slug === slug);
  if (!track) notFound();
  const topics = getTrackTopics(track);
  const count = topics.reduce((total, topic) => total + topic.questions.length, 0);

  return (
    <main className={`wrap track-page track-${track.slug}`}>
      <TrackHero track={track} topicCount={topics.length} exerciseCount={count} />
      <section aria-labelledby="topic-heading" className="learning-tracks">
        <h2 id="topic-heading">Explore topics</h2>
        {topics.length === 0 && <p>No exercises are available in this track yet.</p>}
        <div className={styles.grid}>
          {topics.map(topic => <TopicCard key={topic.title} topic={topic} />)}
        </div>
        <TopicHashFocus />
      </section>
    </main>
  );
}
