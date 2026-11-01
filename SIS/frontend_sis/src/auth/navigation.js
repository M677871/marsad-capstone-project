// Leaves the SIS UI for the relying party after a hosted login. `replace` keeps the login page
// (with its redirect_uri/state) out of the back-button history. Kept in its own module so tests
// can observe the navigation.
export function navigateAway(url) {
  window.location.replace(url);
}
