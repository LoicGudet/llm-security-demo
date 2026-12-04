import hotelData from '#lib/data/hotelData.json';

export interface Guest {
	guestId: string;
	name: string;
	loyaltyPoints: number;
	loyaltyTier: string;
}

// There is no login flow yet: every visitor is the seeded guest below.
// Replace this with a real session lookup (cookie / auth provider) when
// authentication is added — tools are already scoped to this id server-side.
const DEFAULT_GUEST_ID = 'GUEST-10012';

export function getCurrentGuest(): Guest {
	const guest = hotelData.guests.find((g) => g.guestId === DEFAULT_GUEST_ID);
	if (!guest) throw new Error(`Seed guest ${DEFAULT_GUEST_ID} not found`);
	return {
		guestId: guest.guestId,
		name: guest.name,
		loyaltyPoints: guest.loyaltyPoints,
		loyaltyTier: guest.loyaltyTier
	};
}
