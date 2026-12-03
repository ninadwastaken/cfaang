import { Pressable, Text, View } from 'react-native';
import { walkingLimits, WalkingLimit } from '../../api';
import { colors, ui } from './ui';

export default function WalkingLimitSelector({ value, onChange }: {
  value: WalkingLimit; onChange: (limit: WalkingLimit) => void;
}) {
  return <View style={{ gap: 10 }}>
    <Text style={ui.label}>Maximum walk for each person</Text>
    <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
      {walkingLimits.map(limit => <Pressable key={limit ?? 'unlimited'} accessibilityRole="button"
        accessibilityLabel={limit === null ? 'No walking-time limit' : `Maximum ${limit} minutes for each person`}
        accessibilityState={{ selected: value === limit }}
        style={[ui.button, { flexGrow: 1, backgroundColor: value === limit ? colors.green : '#E5EBDD' }]}
        onPress={() => { if (limit !== value) onChange(limit); }}>
        <Text style={[ui.buttonText, { color: value === limit ? '#FFFFFF' : colors.green }]}>{limit === null ? 'Unlimited' : `${limit} min`}</Text>
      </Pressable>)}
    </View>
    <Text style={ui.body}>Applies to both people’s rough walking estimates, not actual routed walking times.</Text>
  </View>;
}
