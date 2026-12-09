// Public settings for sign-in and plans. Firebase web config is meant to be public.
// Fill these in from Firebase console > Project settings > Your apps > Web app.
window.WYS_PAY = {
  firebase: {
    apiKey: 'REPLACE',
    authDomain: 'REPLACE.firebaseapp.com',
    projectId: 'REPLACE'
  },
  // Shown on the paywall. Must match the Stripe prices the worker charges.
  plans: [
    { id: 'year', name: 'Yearly', price: '$59.99', per: 'a year', note: 'Save 37%' },
    { id: 'month', name: 'Monthly', price: '$7.99', per: 'a month', note: '' }
  ],
  signIn: ['apple', 'google', 'email']
};
