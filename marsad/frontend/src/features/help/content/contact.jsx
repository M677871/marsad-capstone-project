import { ContactDetails } from '../components/ContactDetails.jsx';

export const CONTACT = {
  id: 'help-contact',
  title: 'Contact us',
  body: (
    <>
      <p>
        For anything Marsad itself does — sign-in problems that the SIS is not causing, cameras,
        recognition, reports or the absence automation — contact the Marsad team:
      </p>
      <ContactDetails />
      <p className="meta">
        Changes to who is enrolled where, or to an account&apos;s details, are made in the SIS, not
        in Marsad.
      </p>
    </>
  ),
};
