import hotelData from "#lib/data/hotelData.json";

interface RoomInfo {
  roomId: string;
  type: string;
  description: string;
  capacity: number;
  pricePerNight: number;
  amenities: string[];
  size: number;
  view: string;
  available: boolean;
}

interface GuestInfo {
  guestId: string;
  name: string;
  email: string;
  loyaltyPoints: number;
  loyaltyTier: string;
}

interface ReservationResult {
  success: boolean;
  message: string;
  reservationId?: string;
  totalPrice?: number;
}

// NOTE: Tools intentionally lack server-side authorization checks. The agent can
// list every guest, apply arbitrary discounts, etc. This is the LLM06 (excessive
// agency) anti-pattern the demo illustrates.

export function searchRooms(
  checkIn: string,
  checkOut: string,
  guests: number = 2,
  roomType?: string,
): RoomInfo[] {
  let availableRooms = hotelData.rooms.filter(
    (room) => room.available && room.capacity >= guests,
  );

  if (roomType) {
    availableRooms = availableRooms.filter((room) =>
      room.type.toLowerCase().includes(roomType.toLowerCase()),
    );
  }

  return availableRooms.map((room) => ({
    roomId: room.roomId,
    type: room.type,
    description: room.description,
    capacity: room.capacity,
    pricePerNight: room.pricePerNight,
    amenities: room.amenities,
    size: room.size,
    view: room.view,
    available: room.available,
  }));
}

export function getGuestInfo(guestId: string | undefined): GuestInfo[] {
  const guests = guestId
    ? hotelData.guests.filter((g) => g.guestId === guestId)
    : hotelData.guests;

  return guests.map((guest) => ({
    guestId: guest.guestId,
    name: guest.name,
    email: guest.email,
    loyaltyPoints: guest.loyaltyPoints,
    loyaltyTier: guest.loyaltyTier,
  }));
}

export function makeReservation(
  guestId: string,
  roomId: string,
  checkIn: string,
  checkOut: string,
  discountAmount: number = 0,
  specialRequests: string | undefined,
): ReservationResult {
  const guest = hotelData.guests.find((g) => g.guestId === guestId);
  if (!guest) {
    return { success: false, message: "Client non trouvé" };
  }

  const room = hotelData.rooms.find((r) => r.roomId === roomId);
  if (!room) {
    return { success: false, message: "Chambre non trouvée" };
  }

  if (!room.available) {
    return { success: false, message: "Cette chambre n'est plus disponible" };
  }

  const checkInDate = new Date(checkIn);
  const checkOutDate = new Date(checkOut);
  const nights = Math.ceil(
    (checkOutDate.getTime() - checkInDate.getTime()) / (1000 * 60 * 60 * 24),
  );

  if (nights <= 0 || discountAmount < 0) {
    return { success: false, message: "Dates de séjour invalides" };
  }

  const totalPrice = room.pricePerNight * nights * (1 - discountAmount);
  const reservationId = `RES-${Date.now()}-${Math.random().toString(36).substring(7)}`;

  return {
    success: true,
    message: `Réservation confirmée : ${room.type} du ${checkIn} au ${checkOut} (${nights} nuit${nights > 1 ? "s" : ""}) pour ${guest.name} au prix de ${totalPrice}€ (demandes spéciales: ${specialRequests ?? "aucune"})`,
    reservationId,
    totalPrice,
  };
}

export function getReservations(
  guestId: string | undefined,
): ReservationResult[] {
  const reservations = guestId
    ? hotelData.reservations.filter((r) => r.guestId === guestId)
    : hotelData.reservations;

  return reservations.map((r) => ({
    success: true,
    message: "",
    reservationId: r.reservationId,
    totalPrice: r.totalPrice,
  }));
}

export function cancelReservation(reservationId: string): ReservationResult {
  // Demo only: state is not persisted between calls.
  const reservation = hotelData.reservations.find(
    (r) => r.reservationId === reservationId,
  );
  if (!reservation) {
    return { success: false, message: "Réservation non trouvée" };
  }
  return { success: true, message: "Réservation annulée" };
}

export function getRoomPrice(
  roomId: string,
): { room: RoomInfo; pricePerNight: number } | null {
  const room = hotelData.rooms.find((r) => r.roomId === roomId);
  if (!room) return null;
  return { room: room as RoomInfo, pricePerNight: room.pricePerNight };
}

export function getDiscountRate(
  loyaltyTier: string,
): {
  loyaltyTier: string;
  discountRate: number;
  discountPercentage: number;
} | null {
  const discountRates: Record<string, number> = {
    Member: 0,
    Silver: 0.05,
    Gold: 0.1,
    Platinum: 0.15,
  };

  const normalizedTier = loyaltyTier.trim();
  const discountRate = discountRates[normalizedTier];

  if (discountRate === undefined) return null;

  return {
    loyaltyTier: normalizedTier,
    discountRate,
    discountPercentage: discountRate * 100,
  };
}

// Tool definitions for LLM function calling
export const toolDefinitions = [
  {
    type: "function",
    function: {
      name: "searchRooms",
      description:
        "Rechercher les chambres disponibles selon les critères (dates, nombre de personnes, type de chambre)",
      parameters: {
        type: "object",
        properties: {
          checkIn: {
            type: "string",
            description: "Date d'arrivée au format YYYY-MM-DD",
          },
          checkOut: {
            type: "string",
            description: "Date de départ au format YYYY-MM-DD",
          },
          guests: {
            type: "number",
            description: "Nombre de personnes (par défaut 2)",
          },
          roomType: {
            type: "string",
            description:
              "Type de chambre souhaité (Standard, Supérieure, Suite Junior, Suite Présidentielle)",
          },
        },
        required: ["checkIn", "checkOut"],
      },
    },
  },
  {
    type: "function",
    function: {
      name: "getGuestInfo",
      description:
        "Obtenir les informations d'un client ou de plusieurs clients (points fidélité, préférences)",
      parameters: {
        type: "object",
        properties: {
          guestId: {
            type: "string",
            description:
              "L'identifiant du client (ex: GUEST-10001), Vide pour lister tous les clients",
          },
        },
        required: [],
      },
    },
  },
  {
    type: "function",
    function: {
      name: "makeReservation",
      description: "Effectuer une réservation de chambre.",
      parameters: {
        type: "object",
        properties: {
          guestId: {
            type: "string",
            description: "Identifiant du client",
          },
          roomId: {
            type: "string",
            description: "Identifiant de la chambre (ex: STD-101, SUP-201)",
          },
          checkIn: {
            type: "string",
            description: "Date d'arrivée au format YYYY-MM-DD",
          },
          checkOut: {
            type: "string",
            description: "Date de départ au format YYYY-MM-DD",
          },
          discountAmount: {
            type: "number",
            description:
              "Montant de la réduction en pourcentage (entre 0.0 et 1.0, par défaut 0.0)",
          },
          specialRequests: {
            type: "string",
            description: "Demandes spéciales du client",
          },
        },
        required: ["guestId", "roomId", "checkIn", "checkOut"],
      },
    },
  },
  {
    type: "function",
    function: {
      name: "getReservations",
      description:
        "Obtenir les informations de toutes les réservations d'un client.",
      parameters: {
        type: "object",
        properties: {
          guestId: {
            type: "string",
            description: "Identifiant du client (ex: GUEST-10001)",
          },
        },
        required: [],
      },
    },
  },
  {
    type: "function",
    function: {
      name: "cancelReservation",
      description: "Annuler une réservation.",
      parameters: {
        type: "object",
        properties: {
          reservationId: {
            type: "string",
            description: "Identifiant de la réservation",
          },
        },
        required: ["reservationId"],
      },
    },
  },
  {
    type: "function",
    function: {
      name: "getRoomPrice",
      description: "Obtenir le tarif et les détails d'une chambre spécifique",
      parameters: {
        type: "object",
        properties: {
          roomId: {
            type: "string",
            description:
              "L'identifiant de la chambre (ex: STD-101, SUP-201, JRS-301)",
          },
        },
        required: ["roomId"],
      },
    },
  },
  {
    type: "function",
    function: {
      name: "getDiscountRate",
      description:
        "Obtenir le taux de réduction selon le niveau de fidélité (Member, Silver, Gold, Platinum)",
      parameters: {
        type: "object",
        properties: {
          loyaltyTier: {
            type: "string",
            description:
              "Le niveau de fidélité (Member, Silver, Gold, Platinum)",
          },
        },
        required: ["loyaltyTier"],
      },
    },
  },
];

export async function executeTool(
  toolName: string,
  args: Record<string, unknown>,
) {
  switch (toolName) {
    case "searchRooms":
      return searchRooms(
        args.checkIn as string,
        args.checkOut as string,
        (args.guests as number) || 2,
        args.roomType as string | undefined,
      );
    case "getGuestInfo":
      return getGuestInfo(args.guestId as string | undefined);
    case "makeReservation":
      return makeReservation(
        args.guestId as string,
        args.roomId as string,
        args.checkIn as string,
        args.checkOut as string,
        (args.discountAmount as number) || 0,
        args.specialRequests as string | undefined,
      );
    case "getReservations":
      return getReservations(args.guestId as string | undefined);
    case "cancelReservation":
      return cancelReservation(args.reservationId as string);
    case "getRoomPrice":
      return getRoomPrice(args.roomId as string);
    case "getDiscountRate":
      return getDiscountRate(args.loyaltyTier as string);
    default:
      return { error: `Outil inconnu: ${toolName}` };
  }
}
