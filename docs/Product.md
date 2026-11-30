The problem
Build the booking backend for limited-capacity events - a concert, a bus, a workshop, your choice. Each event has a fixed number of seats, and the popular ones get rushed. Your job is the part that is easy to get wrong and hard to fake: handing out exactly the seats that exist, fairly, under load.

What the app must do
Accounts - sign up and log in.
Create an event - an organiser creates an event with a name and a fixed capacity (number of seats).
Browse - anyone signed in can list events and see live availability.
Hold - a user places a short-lived hold on 1 to N seats, with a visible TTL (e.g. 2 minutes).
Confirm - the user confirms a hold into a booking. Confirmation must be idempotent: the client sends an idempotency key, and a retry of the same confirm returns the same booking - it never creates a second one.
Cancel / expire - cancelling a hold or booking, or letting a hold's TTL lapse, returns those seats to inventory.
My bookings - a page listing the signed-in user's own holds and bookings.
The guarantees we test (this is the challenge)
G1 - No oversell, ever. At every moment active_holds + confirmed_bookings <= capacity. Two people claiming the last seat at the same instant must not both succeed. We fire concurrent requests at one event and count; one seat over capacity is a fail. This must be a database guarantee - a row lock, a conditional UPDATE ... WHERE remaining >= :n, a unique/exclusion constraint, or serializable with retry - not an if check in application code.
G2 - Holds release themselves. An unconfirmed hold stops counting against capacity once its TTL passes, and those seats become bookable again. A background sweeper or lazy expiry-on-read both count.
G3 - Confirm is idempotent. The same confirm request, retried with the same idempotency key, yields exactly one booking and returns the stored result.
G4 - Owners only. A user can confirm or cancel only their own hold/booking; naming someone else's id must be refused server-side, not hidden in the UI.
G5 - The books reconcile. available = capacity - active_holds - confirmed_bookings, exactly, with no seat lost or double-counted.
Deliverables
A deployed, working app - a public link we can open.
A GitHub repository - private until the deadline, then public; put the link on the form.
A PROMPTS.md written as you go: where the AI was wrong and what you did about it.
The submission form on the site, filled in.
Tech
Any stack, any database. It must deploy to a public URL and use a real database, not in-memory state that resets. Commit to GitHub as you work - we read the history.

How to use this site
Three things, in order: fill in your profile, build and deploy your app, then fill in one form and tick a box. That is the whole site.

Step 1 - Fill in your profile
Open My Profile (/user/profile) and complete it:

Your full name and phone number
College, degree, branch, year of passing, CGPA, any active backlogs
A link to your resume (a Google Drive link is fine - set it to "anyone with the link")
You cannot start your submission until this is complete.

Step 2 - Build and deploy
Read the problem statement, build it, and put it in two places:

A public GitHub repository. Commit as you work - we read the commit history, and one single commit at the end looks like copy-paste. Keep it private until the deadline, then make it public.
A live URL that opens for a stranger. Vercel, Netlify and Render are free and need no credit card.
Keep a PROMPTS.md in your repository while you work, not at the end. At least five dated entries: what you asked for, what the tool produced, what was wrong with it, and what you did instead, with a link to the commit. At least two of them about concurrency, the no-oversell guarantee, idempotency or authorisation - that is where a confident wrong answer costs the most here.

Step 3 - Fill in the form and hand it in
Click My submission. Everything we mark is on that one page: your two links and six questions. Save as often as you like; tick "I am done. Submit this for evaluation." when you want it evaluated. You can keep editing right up to the deadline.

How we mark (out of 100)
Area	Marks
Core correctness & concurrency - no oversell, holds release, books reconcile	35
Integrity & edge cases - idempotent confirm, races, overflow, zero/negative	15
Functionality - the flows work end to end	15
AI-PROMPTS - an honest, specific PROMPTS.md	15
Engineering - structure, tests, migrations, config	10
Documentation - README, run & deploy steps	10
Pass mark: 70. Hard gate - fail any one and the submission fails regardless of total:

G1 No oversell under concurrent requests - a real database guarantee (a row lock, a conditional UPDATE ... WHERE remaining >= n with a rows-affected check, a unique/exclusion constraint, or serializable + retry), not an if in application code.
G2 Holds release their seats when the TTL lapses.
G3 Confirm is idempotent - the same idempotency key yields exactly one booking.
G4 A user can confirm or cancel only their own hold/booking, checked server-side.
Grounds for rejection
Sharing your code, repository or account. If two submissions are substantially the same, both are rejected - we do not investigate who copied whom.
Making the repository public before the deadline.
Submitting work that is not yours - a tutorial, a found repo, anyone else's.
Faking commit history or claiming features that do not work.
Pointing anything malicious at our systems or another candidate's deployment.
Submitting code you cannot explain - shortlisted candidates walk through it and change it live.
Using AI is allowed and expected. Using another person is not.