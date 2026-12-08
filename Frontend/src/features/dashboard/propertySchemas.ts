import { z } from 'zod'

export const propertyCreateSchema = z.object({
  name: z.string().trim().min(1, 'Enter a property name.').max(160, 'Name must be 160 characters or fewer.'),
  description: z.string(),
  property_type: z.enum(['PG', 'FLAT', 'HOSTEL', 'COLIVING']),
  gender_preference: z.enum(['ANY', 'MALE', 'FEMALE']),
  address_line1: z.string().trim().min(1, 'Enter the street address.').max(200, 'Address must be 200 characters or fewer.'),
  address_line2: z.string().max(200, 'Address must be 200 characters or fewer.'),
  locality: z.string().trim().min(1, 'Enter the area or locality.').max(120, 'Locality must be 120 characters or fewer.'),
  city: z.string().trim().min(1, 'Enter a city.').max(100, 'City must be 100 characters or fewer.'),
  state: z.string().trim().min(1, 'Enter a state.').max(100, 'State must be 100 characters or fewer.'),
  pincode: z.string().trim().min(4, 'Enter a valid PIN code.').max(10, 'PIN code must be 10 characters or fewer.'),
  contact_phone: z.string().max(20, 'Phone number must be 20 characters or fewer.'),
})

export type PropertyCreateValues = z.infer<typeof propertyCreateSchema>
