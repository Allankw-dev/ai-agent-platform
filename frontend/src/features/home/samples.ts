/** Made-up requests for the home page. They use only what agents can do today. */
export const SAMPLES = [
  {
    id: "figures",
    agent: "Daily figures",
    wants: "wants to post to Slack",
    text: "Yesterday: 14 orders, KES 86,400 in sales. That is 3 more than the day before.",
    goesTo: "Slack, sales channel",
  },
  {
    id: "prices",
    agent: "Price list keeper",
    wants: "wants to change your website",
    text: "Large market basket: from KES 2,200 to KES 2,350.",
    goesTo: "Your website",
  },
  {
    id: "notice",
    agent: "Announcement writer",
    wants: "wants to post to Slack",
    text: "We close at 1 pm on Saturday for stocktaking. Orders go out again on Monday.",
    goesTo: "Slack, everyone",
  },
];
