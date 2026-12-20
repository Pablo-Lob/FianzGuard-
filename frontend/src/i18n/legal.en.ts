import type { legalEs } from './legal.es.ts';

export const legalEn: typeof legalEs = {
  link: 'Legal notice and privacy',
  title: 'Legal notice and privacy policy',
  draft: 'Draft from an academic project, not reviewed by a legal professional. Version of 20 December 2026.',
  deposit: 'For residential leases in Spain, the statutory deposit is one month of rent (art. 36.1 of Law 29/1994 on Urban Leases). Additional guarantees are separate.',
  calcScope: 'You type the costs. The result is an indicative subtraction: it does not decide what the landlord may keep and binds neither party.',
  sections: [
    {
      title: 'Who is responsible',
      items: [
        'FianzaGuard is a university project (Computer Engineering Capstone, UAX) with no public service: it runs on the computer of whoever installs it.',
        'Whoever installs it and uses it with other people’s data is the data controller. They must first state their identity and a contact here.',
        'Hosting: none. There is no external provider while it runs locally.',
      ],
    },
    {
      title: 'Legal notice',
      items: [
        'FianzaGuard is a minimum viable product built for a university project. It is not a commercial service, charges nothing and comes with no guarantee of availability or data retention. Do not rely on it as your only copy of your evidence.',
        'It gives no legal advice. The seal lets you check whether a report changed after it was closed; it does not prove that its contents are true, it is not a qualified electronic signature and it does not guarantee admission as evidence. The drawn signature is optional and does not prove identity.',
      ],
    },
    {
      title: 'What data is processed',
      items: [
        'Account: email, display name and password (a cryptographic digest is stored, not the password).',
        'Home: address, short name, contract start date, deposit amount and the role of each party.',
        'Inspection: conditions, notes, comments, photos, dates and the change history.',
        'Signature: full name and, if you draw one, the image of the stroke.',
        'Technical: single-use invitations and, in the server version, logs that may include your IP address.',
        'Photos are re-encoded and the stored copy carries no EXIF metadata or geolocation. The original file is not kept; its SHA-256 fingerprint is. Whatever is visible in the photo is stored as is: avoid people, documents or number plates.',
      ],
    },
    {
      title: 'Purposes and legal basis',
      items: [
        'Providing the service you ask for (account, inspections, signatures and reports): performance of the relationship with you (art. 6.1.b GDPR).',
        'Keeping sealed records for the other party and protecting the service: legitimate interest in preserving evidence and in security (art. 6.1.f GDPR).',
        'There is no advertising, analytics, profiling or automated decision-making, and no data is sold.',
      ],
    },
    {
      title: 'Who can see it',
      items: [
        'The other party of the home sees the home data, the inspection and the signers’ names. Anyone holding an invitation link sees your display name and the short name of the home.',
        'Anyone with an inspection identifier can use public verification: they see the type, status, dates, counts and fingerprints, but not the address, names or notes.',
        'Running locally, no provider is involved and no data leaves the European Economic Area. If it is published on the internet, the hosting provider will be a data processor and must be identified here.',
        'PDF files that someone downloads are outside our control.',
      ],
    },
    {
      title: 'Notes and comments: they cannot be deleted',
      items: [
        'Notes and comments are free text that becomes part of the audit chain. Once an inspection is sealed they cannot be changed or deleted, not even by deleting your account.',
        'Do not write names, phone numbers, identity documents, health data or any other personal data in them, yours or anyone else’s. Before sealing, editing a note does not remove the earlier text from the history either.',
      ],
    },
    {
      title: 'Retention and account deletion',
      items: [
        'Nothing is deleted automatically with age: data is kept until you delete your account, unless the project is taken down. You can delete it from “My homes”.',
        'Deletion removes the drafts where only you acted, your email, password and display name and, in sealed records, your signer name, your drawn signature and the stored PDF. Drafts that include contributions from the other party are kept for them, without signatures; your photos, notes and comments in them remain. Unused invitations are deleted; used ones are kept, with internal identifiers and dates only.',
        'Sealed records keep photos, notes, comments, dates, fingerprints, an internal identifier and the home data, and the other party keeps access. The result is therefore pseudonymisation, not guaranteed anonymity.',
      ],
    },
    {
      title: 'Demo mode',
      items: [
        'The demo has no data server: what you enter is stored in your browser (IndexedDB) and is not sent. The website host may log your IP address.',
        'To remove everything, clear this site’s data in your browser. Neither “Delete my account” nor “Reset demo” alone guarantees complete erasure.',
      ],
    },
    {
      title: 'Cookies and local storage',
      items: [
        'No cookies or trackers are used. Only the browser storage needed to work: the chosen language, the session and, in the demo, its data.',
      ],
    },
    {
      title: 'Your rights',
      items: [
        'You can request access, rectification, erasure, restriction, portability or object by writing to the controller of the installation you use. Part of the sealed records may be kept for the defence of legal claims (art. 17.3.e GDPR).',
        'You can lodge a complaint with the Spanish Data Protection Agency (www.aepd.es).',
      ],
    },
  ],
};
