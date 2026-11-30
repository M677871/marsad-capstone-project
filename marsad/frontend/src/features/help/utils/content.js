import { CATEGORIES, CATEGORY, ROLE_NAME, isFor, isReachable } from '../data/categories.js';
import { FAQ } from '../data/faq.jsx';
import { PRACTICE } from '../data/practice.js';
import { GUIDE, GUIDES } from '../data/troubleshooting.jsx';
import { TOPIC, TOPICS } from '../data/topics.jsx';
import { TUTORIALS } from '../data/tutorials.jsx';
import { textOf } from './search.js';

export const helpLink = (id) => (id ? `/help#${id}` : '/help');

const FAQ_IDS = new Set(FAQ.map((item) => item.id));
const PRACTICE_IDS = new Set(PRACTICE.map((item) => item.id));
// The old single-page Help's anchors, so links to them keep working.
const LEGACY = {
  'help-troubleshooting': 'troubleshooting',
  ...Object.fromEntries(TOPICS.flatMap((topic) => (topic.legacy ?? []).map((old) => [old, topic.id]))),
};

// What the URL's hash asks for. Anything unknown, or a restricted topic for someone else, is home.
export function resolveView(hash, role) {
  let id = (hash ?? '').replace(/^#/, '');
  try {
    id = decodeURIComponent(id);
  } catch {
    return { kind: 'home' };
  }
  id = LEGACY[id] ?? id;
  if (!id) return { kind: 'home' };
  if (id === 'faq') return { kind: 'faq' };
  if (FAQ_IDS.has(id)) return { kind: 'faq', item: id };
  if (id === 'troubleshooting') return { kind: 'troubleshooting' };
  if (GUIDE[id]) return { kind: 'guide', id };
  if (PRACTICE_IDS.has(id)) return { kind: 'practice', id };
  if (TOPIC[id] && isReachable(TOPIC[id], role)) return { kind: 'topic', id };
  return { kind: 'home' };
}

// The reader's own topics first (in the order the categories run), then everyone else's.
export function topicsFor(role) {
  const ordered = CATEGORIES.flatMap((category) => TOPICS.filter((topic) => topic.category === category.id));
  return {
    own: ordered.filter((topic) => isFor(topic, role)),
    other: ordered.filter((topic) => !isFor(topic, role) && isReachable(topic, role)),
  };
}

export function rolesLabel(roles) {
  if (!roles || roles.length === 3) return 'For everyone';
  const names = roles.map((role) => ROLE_NAME[role]);
  return `For ${names.join(' and ')}`;
}

export function categoryTitle(id) {
  return CATEGORY[id]?.title ?? '';
}

function guideText(guide) {
  return Object.values(guide.nodes)
    .map((node) =>
      node.solution ? textOf(node.solution) : `${node.question} ${node.options.map((o) => o.label).join(' ')}`,
    )
    .join(' ');
}

// One searchable entry per topic, tutorial step, question, guide and practice.
export function buildIndex(role) {
  const entries = [];
  for (const topic of TOPICS) {
    if (!isReachable(topic, role)) continue;
    const own = isFor(topic, role);
    const category = categoryTitle(topic.category);
    entries.push({
      key: `topic:${topic.id}`,
      id: topic.id,
      kind: 'Topic',
      category,
      own,
      roles: topic.roles,
      title: topic.title,
      text: [topic.summary, textOf(topic.body), topic.keywords ?? ''].join(' '),
    });
    const tutorial = topic.tutorial ? TUTORIALS[topic.tutorial] : null;
    tutorial?.steps.forEach((step, index) => {
      entries.push({
        key: `step:${topic.id}:${index}`,
        id: topic.id,
        kind: 'Tutorial',
        category,
        own,
        roles: topic.roles,
        title: `${topic.title} · step ${index + 1}: ${step.title}`,
        text: textOf(step.body),
      });
    });
  }
  for (const item of FAQ) {
    if (!isReachable(item, role)) continue;
    entries.push({
      key: `faq:${item.id}`,
      id: item.id,
      kind: 'Question',
      category: 'FAQ',
      own: isFor(item, role),
      roles: item.roles,
      title: item.question,
      text: textOf(item.answer),
    });
  }
  for (const guide of GUIDES) {
    if (!isReachable(guide, role)) continue;
    entries.push({
      key: `guide:${guide.id}`,
      id: guide.id,
      kind: 'Troubleshooting',
      category: 'Troubleshooting',
      own: isFor(guide, role),
      roles: guide.roles,
      title: guide.title,
      text: guideText(guide),
    });
  }
  for (const practice of PRACTICE) {
    const topic = TOPIC[practice.topic];
    entries.push({
      key: `practice:${practice.id}`,
      id: practice.id,
      kind: 'Practice',
      category: 'Practice',
      own: isFor(topic, role),
      roles: topic.roles,
      title: practice.title,
      text: practice.summary,
    });
  }
  return entries;
}
