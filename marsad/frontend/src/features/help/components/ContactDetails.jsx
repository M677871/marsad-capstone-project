// Placeholder contact details for the demo: the reserved `.example` domain and a dummy number,
// so nothing here can reach a real person. Replace both before a real deployment.
const SUPPORT_EMAIL = 'support@marsad.example';
const SUPPORT_PHONE = '+961 1 000 000';

export function ContactDetails() {
  return (
    <dl className="contact-details">
      <dt>Email</dt>
      <dd>
        <a href={`mailto:${SUPPORT_EMAIL}`}>{SUPPORT_EMAIL}</a>
      </dd>
      <dt>Phone</dt>
      <dd>
        <a href={`tel:${SUPPORT_PHONE.replace(/\s+/g, '')}`}>{SUPPORT_PHONE}</a>
      </dd>
      <dt>Hours</dt>
      <dd>Monday to Friday, 8:00 to 17:00</dd>
    </dl>
  );
}
