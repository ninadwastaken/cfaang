import { Pressable, Text, View } from 'react-native';
import { colors, ui } from './ui';

export default function OpenNowToggle({ value, onChange }: {
  value: boolean; onChange: (openNow: boolean) => void;
}) {
  return <View style={{ gap: 10 }}>
    <Text style={ui.label}>Opening hours</Text>
    <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
      {([{ open: false, label: 'Any time' }, { open: true, label: 'Open now' }] as const).map(option =>
        <Pressable key={option.label} accessibilityRole="button"
          accessibilityLabel={option.open ? 'Only show places that are open now' : 'Show places whether or not they are open'}
          accessibilityState={{ selected: value === option.open }}
          style={[ui.button, { flexGrow: 1, backgroundColor: value === option.open ? colors.green : '#E5EBDD' }]}
          onPress={() => { if (option.open !== value) onChange(option.open); }}>
          <Text style={[ui.buttonText, { color: value === option.open ? '#FFFFFF' : colors.green }]}>{option.label}</Text>
        </Pressable>)}
    </View>
    <Text style={ui.body}>Open now hides places whose listed hours say they are closed. Places with no listed hours still show up.</Text>
  </View>;
}
