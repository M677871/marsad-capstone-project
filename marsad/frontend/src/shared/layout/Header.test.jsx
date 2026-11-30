import { fireEvent, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import {
  BRANDING,
  DIRECTOR_ME,
  INSTRUCTOR_ME,
  STUDENT_ME,
  adminSession,
  mockApi,
  renderApp,
  sisSession,
} from '../../test/utils.jsx';

const routes = (me) => ({
  'GET /api/me': [200, me],
  'GET /api/branding': [200, BRANDING],
  'GET /api/dashboard/today': [200, { sessions: [] }],
  'GET /api/drop-prompts': [200, []],
  'GET /api/notifications': [200, []],
  'GET /api/notifications/channels': [200, []],
});

const TOOLS = ['Face enrollment', 'Absence automation', 'Notifications'];
const toolLink = (name) => screen.queryByRole('link', { name });

describe('header', () => {
  it('keeps the nav to the five spec items and tucks the tools into the user menu', async () => {
    mockApi(routes(DIRECTOR_ME));
    renderApp('/dashboard', { session: sisSession });

    const nav = await screen.findByRole('navigation', { name: 'Main' });
    expect(within(nav).getAllByRole('link')).toHaveLength(5);
    for (const name of TOOLS) expect(toolLink(name)).not.toBeInTheDocument();

    const trigger = screen.getByRole('button', { name: /Amine Bitar/ });
    expect(trigger).toHaveAttribute('aria-expanded', 'false');
    await userEvent.setup().click(trigger);

    expect(trigger).toHaveAttribute('aria-expanded', 'true');
    for (const name of TOOLS) expect(toolLink(name)).toBeInTheDocument();
  });

  it('gives an instructor only the tools that are theirs', async () => {
    mockApi(routes(INSTRUCTOR_ME));
    renderApp('/dashboard', { session: sisSession });
    await userEvent.setup().click(await screen.findByRole('button', { name: /Charbel Fakhri/ }));

    expect(toolLink('Notifications')).toBeInTheDocument();
    expect(toolLink('Face enrollment')).not.toBeInTheDocument();
    expect(toolLink('Absence automation')).not.toBeInTheDocument();
  });

  it('gives a student a plain identity rather than a menu that opens onto nothing', async () => {
    mockApi(routes(STUDENT_ME));
    renderApp('/dashboard', { session: sisSession });

    await screen.findByRole('navigation', { name: 'Main' });
    expect(screen.getByText('Sara Nassar')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Sara Nassar/ })).not.toBeInTheDocument();
  });

  it('keeps Sign out and the theme switch one click away, outside the menu', async () => {
    mockApi(routes(DIRECTOR_ME));
    renderApp('/dashboard', { session: sisSession });
    await screen.findByRole('navigation', { name: 'Main' });

    expect(screen.getByRole('button', { name: 'Sign out' })).toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: /^Switch to (light|dark) mode$/ }),
    ).toBeInTheDocument();
  });

  it('closes on Escape and hands focus back to the button that opened it', async () => {
    mockApi(routes(DIRECTOR_ME));
    renderApp('/dashboard', { session: sisSession });
    const user = userEvent.setup();
    const trigger = await screen.findByRole('button', { name: /Amine Bitar/ });

    await user.click(trigger);
    expect(toolLink('Face enrollment')).toBeInTheDocument();
    await user.keyboard('{Escape}');

    expect(toolLink('Face enrollment')).not.toBeInTheDocument();
    expect(trigger).toHaveFocus();
  });

  it('closes when you click anywhere else', async () => {
    mockApi(routes(DIRECTOR_ME));
    renderApp('/dashboard', { session: sisSession });
    const user = userEvent.setup();

    await user.click(await screen.findByRole('button', { name: /Amine Bitar/ }));
    expect(toolLink('Face enrollment')).toBeInTheDocument();
    await user.click(document.body);

    expect(toolLink('Face enrollment')).not.toBeInTheDocument();
  });

  it('closes once you have chosen a page, and goes there', async () => {
    mockApi(routes(DIRECTOR_ME));
    renderApp('/dashboard', { session: sisSession });
    const user = userEvent.setup();

    await user.click(await screen.findByRole('button', { name: /Amine Bitar/ }));
    await user.click(toolLink('Notifications'));

    expect(await screen.findByRole('heading', { name: 'Notifications' })).toBeInTheDocument();
    expect(toolLink('Face enrollment')).not.toBeInTheDocument();
  });

  // Below 768px the bar shows only the logo, the theme switch and this button; CSS hides the user
  // menu and Sign out there, and everything they offer is in the panel the button opens.
  async function openPhoneMenu(me) {
    mockApi(routes(me));
    renderApp('/dashboard', { session: sisSession });
    const user = userEvent.setup();
    const toggle = await screen.findByRole('button', { name: 'Menu' });
    expect(toggle).toHaveAttribute('aria-expanded', 'false');
    await user.click(toggle);
    expect(toggle).toHaveAttribute('aria-expanded', 'true');
    return { user, toggle, panel: document.getElementById(toggle.getAttribute('aria-controls')) };
  }

  it('shows three lines rather than the word Menu, which only a screen reader hears', async () => {
    mockApi(routes(DIRECTOR_ME));
    renderApp('/dashboard', { session: sisSession });
    const toggle = await screen.findByRole('button', { name: 'Menu' });
    expect(within(toggle).getByText('Menu')).toHaveClass('visually-hidden');
  });

  it('puts the five pages, the person, their tools and Sign out in the phone menu', async () => {
    const { panel } = await openPhoneMenu(DIRECTOR_ME);

    const nav = within(panel).getByRole('navigation', { name: 'Main' });
    expect(within(nav).getAllByRole('link')).toHaveLength(5);
    expect(within(panel).getByText('Amine Bitar')).toBeInTheDocument();
    const tools = within(panel).getByRole('list', { name: 'Your tools' });
    expect(within(tools).getAllByRole('link').map((link) => link.textContent)).toEqual(TOOLS);
    expect(within(panel).getByRole('button', { name: 'Sign out' })).toBeInTheDocument();
  });

  it('gives a student the person and Sign out in the phone menu, with no tools', async () => {
    const { panel } = await openPhoneMenu(STUDENT_ME);

    expect(within(panel).getByText('Sara Nassar')).toBeInTheDocument();
    expect(within(panel).queryByRole('list', { name: 'Your tools' })).not.toBeInTheDocument();
    expect(within(panel).getByRole('button', { name: 'Sign out' })).toBeInTheDocument();
  });

  it('closes the phone menu once a tool is chosen, and goes there', async () => {
    const { user, toggle, panel } = await openPhoneMenu(DIRECTOR_ME);

    await user.click(within(panel).getByRole('link', { name: 'Notifications' }));

    expect(await screen.findByRole('heading', { name: 'Notifications' })).toBeInTheDocument();
    expect(toggle).toHaveAttribute('aria-expanded', 'false');
    expect(screen.queryByRole('list', { name: 'Your tools' })).not.toBeInTheDocument();
  });

  it('signs out from the phone menu', async () => {
    const { user, panel } = await openPhoneMenu(INSTRUCTOR_ME);

    await user.click(within(panel).getByRole('button', { name: 'Sign out' }));

    expect(await screen.findByRole('form', { name: 'Sign in' })).toBeInTheDocument();
  });

  it('marks the current page in the nav', async () => {
    mockApi(routes(DIRECTOR_ME));
    renderApp('/dashboard', { session: sisSession });
    const nav = await screen.findByRole('navigation', { name: 'Main' });
    expect(within(nav).getByRole('link', { name: 'Dashboard' })).toHaveClass('active');
    expect(within(nav).getByRole('link', { name: 'Help' })).not.toHaveClass('active');
  });
});

describe('university logo', () => {
  async function logoWith(width, height) {
    mockApi(routes(DIRECTOR_ME));
    renderApp('/dashboard', { session: sisSession });
    const logo = await screen.findByAltText('Demo University logo');
    Object.defineProperty(logo, 'naturalWidth', { value: width, configurable: true });
    Object.defineProperty(logo, 'naturalHeight', { value: height, configurable: true });
    fireEvent.load(logo);
    return logo;
  }

  it('clips a square logo to a circle, which removes its white corners', async () => {
    expect(await logoWith(543, 543)).toHaveClass('logo-round');
  });

  it('treats anything wider than that as a wordmark and leaves it unclipped', async () => {
    const logo = await logoWith(400, 120);
    expect(logo).toHaveClass('logo-wide');
    expect(logo).not.toHaveClass('logo-round');
  });

  it('leaves a logo alone until it knows how big it is', async () => {
    mockApi(routes(DIRECTOR_ME));
    renderApp('/dashboard', { session: sisSession });
    const logo = await screen.findByAltText('Demo University logo');
    expect(logo).not.toHaveClass('logo-round');
    expect(logo).not.toHaveClass('logo-wide');
  });
});

describe('footer', () => {
  it('shows the version and a way to Help, with the separator hidden from screen readers', async () => {
    mockApi(routes(DIRECTOR_ME));
    renderApp('/dashboard', { session: sisSession });
    await screen.findByRole('navigation', { name: 'Main' });

    const footer = screen.getByRole('contentinfo');
    expect(within(footer).getByText('Marsad v0.1.0')).toBeInTheDocument();
    expect(within(footer).getByRole('link', { name: 'Help' })).toBeInTheDocument();
    for (const separator of within(footer).getAllByText('·')) {
      expect(separator).toHaveAttribute('aria-hidden', 'true');
    }
  });

  it('gives a director Privacy and Contact us links', async () => {
    mockApi(routes(DIRECTOR_ME));
    renderApp('/dashboard', { session: sisSession });
    await screen.findByRole('navigation', { name: 'Main' });

    const footer = screen.getByRole('contentinfo');
    expect(within(footer).getByRole('link', { name: 'Privacy' })).toHaveAttribute('href', '/privacy');
    expect(within(footer).getByRole('link', { name: 'Contact us' })).toHaveAttribute('href', '/contact');
  });

  it('gives an instructor and a student Privacy, but not Contact us', async () => {
    for (const me of [INSTRUCTOR_ME, STUDENT_ME]) {
      mockApi(routes(me));
      const { unmount } = renderApp('/dashboard', { session: sisSession });
      await screen.findByRole('navigation', { name: 'Main' });
      const footer = screen.getByRole('contentinfo');
      expect(within(footer).getByRole('link', { name: 'Help' })).toBeInTheDocument();
      expect(within(footer).getByRole('link', { name: 'Privacy' })).toHaveAttribute('href', '/privacy');
      expect(within(footer).queryByRole('link', { name: 'Contact us' })).not.toBeInTheDocument();
      unmount();
    }
  });
});

describe('platform admin header', () => {
  it('shares the same controls: a theme switch and Sign out', async () => {
    mockApi({ 'GET /api/admin/universities': [200, []] });
    renderApp('/admin', { session: adminSession });

    expect(await screen.findByRole('heading', { name: 'Universities' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Sign out' })).toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: /^Switch to (light|dark) mode$/ }),
    ).toBeInTheDocument();
  });
});
