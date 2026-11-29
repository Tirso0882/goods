// Whether checkout can skip payment because gift cards cover the cart.
import { HttpTypes } from "@medusajs/types"

// Medusa's cart type has no `gift_cards`, but a cart paid in full by gift
// cards carries them, with nothing left to pay.
export const isPaidByGiftCard = (cart: HttpTypes.StoreCart) =>
  "gift_cards" in cart &&
  Array.isArray(cart.gift_cards) &&
  cart.gift_cards.length > 0 &&
  cart.total === 0
