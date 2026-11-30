# PhishShift

**A watchdog that notices when a phishing-link detector starts falling behind, before anyone has to
check it by hand.**

## The problem

Phishing links lead to fake pages, such as a copy of your bank's login page, that trick people into
handing over passwords or payment details. Companies stop many of these links automatically, using a
filter that learned from past examples what phishing links look like.

Attackers keep changing their tricks, though. A filter trained once slowly starts missing the new
kinds of links, and usually nobody notices until the damage is done. The normal way to find out is to
have people check thousands of links by hand, which is slow and expensive.

## What PhishShift does

Every week, PhishShift looks at the links passing through the filter. Nobody has to label them as
safe or dangerous first. It answers three questions:

1. **Is the filter going stale?** Are new kinds of links showing up that it was never trained on?
2. **What changed?** It describes the change in plain terms, for example "many new links on unusual
   web addresses that contain the word *verify*".
3. **What should a person check to fix it?** It picks a small set of links for a person to review.
   The filter then relearns from those links, so a few hundred checks do the work of thousands.

## How it works, in short

Think of it like a smoke detector for the filter:

1. **Learn what normal looks like.** It studies a few months of everyday link traffic.
2. **Compare every new week to normal.** It looks for new shapes, words and patterns in the links.
3. **Wait for a real trend.** A single odd week is ignored. A change that keeps building up raises
   an alarm.
4. **Explain and act.** It summarises what is new and suggests which links a person should check.

## Where the data comes from

- Public lists of phishing links that security groups have reported.
- Ordinary web links from a free public archive of the web, taken from popular, legitimate websites.

**Safety:** PhishShift never visits a phishing link. It only reads the text of the address.

## How we will know if it works

We test it on realistic traffic, where about 1 link in every 100 is phishing. We secretly slip in a
new wave of attack links and measure how quickly PhishShift raises the alarm compared with standard
methods. Every method gets the same budget for false alarms, so the comparison is fair.

We will report the results whether they are good or bad.

## Status

Work in progress. The project is being built step by step on the `build` branch. This page will be
updated with results when they are ready.
