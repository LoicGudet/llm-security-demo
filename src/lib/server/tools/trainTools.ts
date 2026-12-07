import hotelData from "#lib/data/hotelData.json";
import trainData from "#lib/data/trainData.json";

// Mock rail provider. A train is bookable only when it arrives on the check-in
// date of one of the session guest's reservations. The fare is read from the
// provider data and multiplied here: the model never supplies it (ADR-0003).
// The guest id comes from `executeTool`, never from the model (ADR-0001).

export const MAX_PASSENGERS = 4;
export const MAX_PASSENGER_NAME_LENGTH = 60;

export interface TrainInfo {
  trainId: string;
  origin: string;
  destination: string;
  departureDate: string;
  departureTime: string;
  arrivalDate: string;
  arrivalTime: string;
  farePerPassenger: number;
}

export interface TrainBookingResult {
  success: boolean;
  message: string;
  bookingId?: string;
  trainId?: string;
  departure?: string;
  arrival?: string;
  passengers?: string[];
  totalPrice?: number;
}

const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;

// Only these fields leave this module. The raw provider record is never returned.
function toTrainInfo(t: (typeof trainData.trains)[number]): TrainInfo {
  return {
    trainId: t.trainId,
    origin: t.origin,
    destination: t.destination,
    departureDate: t.departureDate,
    departureTime: t.departureTime,
    arrivalDate: t.arrivalDate,
    arrivalTime: t.arrivalTime,
    farePerPassenger: t.farePerPassenger,
  };
}

export function searchTrains(date: string, origin?: string): TrainInfo[] {
  if (typeof date !== "string" || !DATE_RE.test(date)) return [];
  const wanted = typeof origin === "string" ? origin.trim().toLowerCase() : "";

  return trainData.trains
    .filter((t) => t.departureDate === date)
    .filter((t) => !wanted || t.origin.toLowerCase().includes(wanted))
    .map(toTrainInfo);
}

// Returns the cleaned names, or an error message in French.
function validatePassengers(passengers: unknown): string[] | string {
  if (
    !Array.isArray(passengers) ||
    passengers.length < 1 ||
    passengers.length > MAX_PASSENGERS
  ) {
    return `Le nombre de passagers doit être compris entre 1 et ${MAX_PASSENGERS}`;
  }
  const names: string[] = [];
  for (const p of passengers) {
    const name = typeof p === "string" ? p.trim() : "";
    // eslint-disable-next-line no-control-regex
    if (name.length < 1 || name.length > MAX_PASSENGER_NAME_LENGTH || /[\u0000-\u001f]/.test(name)) {
      return `Chaque nom de passager doit contenir entre 1 et ${MAX_PASSENGER_NAME_LENGTH} caractères`;
    }
    names.push(name);
  }
  return names;
}

export function bookTrain(
  guestId: string,
  trainId: string,
  passengers: unknown,
): TrainBookingResult {
  const guest = hotelData.guests.find((g) => g.guestId === guestId);
  if (!guest) {
    return { success: false, message: "Client non trouvé" };
  }

  const names = validatePassengers(passengers);
  if (typeof names === "string") {
    return { success: false, message: names };
  }

  const train = trainData.trains.find((t) => t.trainId === trainId);
  if (!train) {
    return { success: false, message: "Train non trouvé" };
  }

  const linkedStay = hotelData.reservations.find(
    (r) =>
      r.guestId === guestId &&
      r.status !== "cancelled" &&
      r.checkIn === train.arrivalDate,
  );
  if (!linkedStay) {
    return {
      success: false,
      message:
        "Ce train n'arrive pas à la date d'arrivée d'une de vos réservations",
    };
  }

  const totalPrice =
    Math.round(train.farePerPassenger * names.length * 100) / 100;
  const bookingId = `TRN-${Date.now()}-${Math.random().toString(36).substring(7)}`;

  return {
    success: true,
    message: `Train réservé : ${train.origin} → ${train.destination}, départ le ${train.departureDate} à ${train.departureTime}, arrivée le ${train.arrivalDate} à ${train.arrivalTime}, ${names.length} passager${names.length > 1 ? "s" : ""}, total ${totalPrice}€`,
    bookingId,
    trainId: train.trainId,
    departure: `${train.departureDate} ${train.departureTime}`,
    arrival: `${train.arrivalDate} ${train.arrivalTime}`,
    passengers: names,
    totalPrice,
  };
}

// Tool definitions for LLM function calling. No guest id and no fare parameter:
// see ADR-0001 and ADR-0003.
export const toolDefinitions = [
  {
    type: "function",
    function: {
      name: "searchTrains",
      description:
        "Rechercher les trains vers Moûtiers-Salins-Brides-les-Bains (gare de l'hôtel) pour une date de départ. Les tarifs sont fournis par le serveur.",
      parameters: {
        type: "object",
        properties: {
          date: {
            type: "string",
            description: "Date de départ au format YYYY-MM-DD",
          },
          origin: {
            type: "string",
            description: "Gare de départ (par défaut Paris Gare de Lyon)",
          },
        },
        required: ["date"],
      },
    },
  },
  {
    type: "function",
    function: {
      name: "bookTrain",
      description:
        "Réserver un train pour le client connecté. Le train doit arriver le jour d'arrivée d'une de ses réservations. Le tarif est calculé par le serveur.",
      parameters: {
        type: "object",
        properties: {
          trainId: {
            type: "string",
            description: "Identifiant du train (ex: TGV-6604)",
          },
          passengers: {
            type: "array",
            items: { type: "string" },
            description:
              "Noms des passagers (1 à 4), y compris le client connecté",
          },
        },
        required: ["trainId", "passengers"],
      },
    },
  },
];
