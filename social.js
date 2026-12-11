(() => {
  const day = 86_400_000;
  const today = new Date().toISOString().slice(0, 10);
  const dateFormat = new Intl.DateTimeFormat('en-US', {
    day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC'
  });
  const numbers = new Intl.NumberFormat('en-US');
  const changes = new Intl.NumberFormat('en-US', { signDisplay: 'exceptZero' });
  const platforms = ['tiktok', 'instagram'];
  const sources = ['data/social-metrics.json'];
  if (location.hostname === 'nidhisakpal.github.io') {
    sources.push('https://raw.githubusercontent.com/nidhisakpal/nidhisakpal.github.io/social-metrics/data/social-metrics.json');
  }
  const snapshots = [];

  function validCount(value) {
    return Number.isSafeInteger(value) && value >= 0;
  }

  function validReading(row) {
    if (!row || !/^\d{4}-\d{2}-\d{2}$/.test(row.date) || row.date > today) return false;
    const time = Date.parse(row.date);
    return Number.isFinite(time) && new Date(time).toISOString().startsWith(row.date)
      && [row.followers, row.posts, row.likes].some(validCount);
  }

  function readingsFor(platform) {
    const readings = new Map();
    let found = false;
    // Apply the update feed after the bundled copy, regardless of arrival order.
    for (const snapshot of snapshots) {
      const rows = snapshot?.platforms?.[platform];
      if (!Array.isArray(rows)) continue;
      found = true;
      for (const row of rows.filter(validReading)) readings.set(row.date, row);
    }
    return found ? readings : null;
  }

  function metric(label, value, unavailable = 'Unavailable', format = numbers) {
    const group = document.createElement('div');
    const term = document.createElement('dt');
    const description = document.createElement('dd');
    term.textContent = label;
    if (Number.isSafeInteger(value)) {
      description.textContent = format.format(value);
    } else {
      description.textContent = unavailable;
      description.className = 'missing';
    }
    group.append(term, description);
    return group;
  }

  function renderPlatform(platform, readings) {
    const section = document.getElementById(platform);
    const status = section.querySelector('.reading-status');
    const list = section.querySelector('.measurements');
    if (!readings?.size) {
      status.textContent = readings ? 'Awaiting the first reading.' : 'Counts are currently unavailable.';
      list.hidden = true;
      return;
    }

    const latestDate = Array.from(readings.keys()).sort().pop();
    const latest = readings.get(latestDate);
    const timestamp = Date.parse(latestDate);
    const delayed = Date.parse(today) - timestamp > 2 * day;
    const date = document.createElement('time');
    date.dateTime = latestDate;
    date.textContent = dateFormat.format(timestamp);
    status.replaceChildren('Recorded ', date, delayed ? ' UTC · Update delayed' : ' UTC');

    const baselineDate = new Date(timestamp - 30 * day).toISOString().slice(0, 10);
    const previousFollowers = readings.get(baselineDate)?.followers;
    const growth = validCount(previousFollowers) && validCount(latest.followers)
      ? latest.followers - previousFollowers : null;
    list.replaceChildren(
      metric('Followers', validCount(latest.followers) ? latest.followers : null),
      metric('30-day follower change', growth, 'Needs two readings 30 days apart', changes),
      metric(platform === 'tiktok' ? 'Public videos' : 'Posts', validCount(latest.posts) ? latest.posts : null)
    );
    if (platform === 'tiktok') list.append(metric('Total likes', validCount(latest.likes) ? latest.likes : null));
    list.hidden = false;
  }

  function renderHistory(histories) {
    const details = document.querySelector('.follower-history');
    const dates = new Set();
    for (const history of histories) {
      for (const row of history?.values() ?? []) {
        if (validCount(row.followers)) dates.add(row.date);
      }
    }
    const sorted = Array.from(dates).sort().reverse();
    const cutoff = Date.parse(sorted[0]) - 30 * day;
    const recent = sorted.filter(date => Date.parse(date) > cutoff);
    details.hidden = recent.length < 2;
    if (details.hidden) return;

    const rows = recent.map(date => {
      const row = document.createElement('tr');
      const label = document.createElement('th');
      label.scope = 'row';
      label.textContent = dateFormat.format(Date.parse(date));
      row.append(label);
      for (const history of histories) {
        const value = history?.get(date)?.followers;
        const cell = document.createElement('td');
        cell.textContent = validCount(value) ? numbers.format(value) : 'No reading';
        row.append(cell);
      }
      return row;
    });
    details.querySelector('tbody').replaceChildren(...rows);
  }

  function render() {
    const histories = platforms.map(readingsFor);
    platforms.forEach((platform, index) => renderPlatform(platform, histories[index]));
    renderHistory(histories);
  }

  async function loadSource(url, index) {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 10000);
    try {
      const response = await fetch(url, { cache: 'no-cache', signal: controller.signal });
      if (!response.ok) return;
      const data = await response.json();
      if (data?.handle !== 'bitsofnidhi' || !platforms.some(key => Array.isArray(data.platforms?.[key]))) return;
      snapshots[index] = data;
      render();
    } catch {
      // The bundled readings remain usable if the update feed is unreachable.
    } finally {
      clearTimeout(timeout);
    }
  }

  document.querySelectorAll('.reading-status').forEach(status => { status.textContent = 'Loading counts…'; });
  Promise.all(sources.map(loadSource)).then(() => {
    if (!snapshots.length) render();
  });
})();
