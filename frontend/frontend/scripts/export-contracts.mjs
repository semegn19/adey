// Export the current Zod wire schemas, not an invented future backend contract.
import { writeFile } from 'node:fs/promises';
import { z } from 'zod';
import { communityEnvelopeSchema, communitySnapshotSchema, placesResponseSchema } from '../src/types/community.ts';
import { commandEnvelopeSchema, featureStateSchema } from '../src/types/features.ts';
const definitions = {
  CommunityMutation: communityEnvelopeSchema,
  CommunitySnapshot: communitySnapshotSchema,
  PlacesResponse: placesResponseSchema,
  FeatureMutation: commandEnvelopeSchema,
  FeatureState: featureStateSchema,
};
const output = Object.fromEntries(Object.entries(definitions).map(([name, schema]) => [name, z.toJSONSchema(schema, { io: 'input' })]));
await writeFile(new URL('../docs/api-schemas.json', import.meta.url), JSON.stringify(output, null, 2) + '\n');
console.log('Updated docs/api-schemas.json from src/types. Auth and support contracts are documented in BACKEND-INTEGRATION.md.');
