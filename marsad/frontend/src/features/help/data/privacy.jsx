// Shared by the Help page and the director's Privacy page, so the two never disagree.
export const PRIVACY = {
  id: 'help-privacy',
  title: 'Privacy',
  body: (
    <ul>
      <li>
        Lectures store no video or image: camera frames are analysed and thrown away, and
        enrollment photos are turned into numbers and discarded.
      </li>
      <li>
        Exams are recorded for integrity review: when something is flagged, a short clip of that
        moment is kept so that a person can look before deciding anything. Clips are shown only
        inside Marsad, to the student&apos;s own instructor and the directors — never to students,
        never emailed or sent by WhatsApp — and are deleted automatically after a set period.
      </li>
      <li>
        Marsad never stores your SIS password: it passes it to the SIS once, when you sign in. The
        SIS stays the record of who is enrolled where.
        Marsad only reads from it, except for dropping a student after an instructor says Yes.
      </li>
      <li>
        Students see only their own records. Instructors see their own sections, and directors see
        their own university.
      </li>
      <li>
        Everything the model suggests stays a suggestion until a person confirms it.
      </li>
    </ul>
  ),
};
